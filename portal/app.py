"""Interface local do piloto; não iniciar com endereço público."""

from datetime import datetime, timedelta
from pathlib import Path
import secrets
import json

from flask import Flask, abort, jsonify, redirect, render_template, request, send_file, session, url_for
from io import BytesIO

from portal.astrocartography import (
    ALL_BODIES,
    BODY_LABELS,
    DEFAULT_BODIES,
    DEFAULT_RADIUS_KM,
    DEFAULT_REGION,
    MAX_RELOCATED_CITIES,
    METHOD_DESCRIPTIONS,
    REGIONS,
    calculate_astrocartography,
    calculate_relocated_chart,
    find_nearby_cities,
    inspect_city_lines,
    resolve_relocated_locations,
    validate_radius_km,
    validate_region,
)
from portal.astrocartography_pdf import export_astrocartography_pdf, render_astrocartography_pdf
from portal.astrocartography_svg import render_map_svg
from portal.domain import element_score, sign_for_longitude, tikun_for_sign
from portal.locations import get_location, search
from portal.pdf import PageLimitError, export_revision, render_revision
from portal.report import POINT_LABELS
from portal.service import calculate_exact, calculate_range
from portal.storage import RevisionConflict, Storage
from portal.natal import EphemerisError


def available_blocks(chart):
    names = {key: label for key, _, label in POINT_LABELS}
    result = [(key, label) for key, _, label in POINT_LABELS if chart['points'].get(key)]
    aspects = {'conjunction': 'conjunção', 'sextile': 'sextil', 'square': 'quadratura', 'trine': 'trígono', 'opposition': 'oposição'}
    for index, aspect in enumerate(chart['aspects']):
        label = f"{names[aspect['first']]} · {aspects[aspect['type']]} · {names[aspect['second']]}"
        result.append((f'aspect_{index}', label))
    return result


def split_corrections(form, start, end):
    split = datetime.fromisoformat(form['split_local'])
    return {'kind': 'corrections', 'segments': [
        {'start': start, 'end': split, 'offset_seconds': int(form['offset_minutes']) * 60,
         'source': form.get('historical_source', '').strip()},
        {'start': split, 'end': end, 'offset_seconds': int(form['second_offset_minutes']) * 60,
         'source': form.get('second_source', '').strip()}]}


def create_app(data_dir=None):
    root = Path(data_dir or Path(__file__).resolve().parent.parent / 'data')
    root.mkdir(parents=True, exist_ok=True)
    store = Storage(root / 'atendimentos.sqlite')
    app = Flask(__name__)
    app.secret_key = secrets.token_bytes(32)
    app.config.update(MAX_CONTENT_LENGTH=1024 * 1024, SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Strict')

    @app.before_request
    def local_only():
        if request.remote_addr not in ('127.0.0.1', '::1') or request.host.split(':')[0] not in ('127.0.0.1', 'localhost', '[::1]'):
            abort(403)
        if request.method == 'POST' and (not session.get('csrf') or request.form.get('csrf') != session['csrf']):
            abort(403)

    @app.context_processor
    def inject_token():
        return {'csrf': session.setdefault('csrf', secrets.token_urlsafe(32))}

    @app.get('/')
    def index():
        return render_template('index.html', appointments=store.list_appointments(), error=request.args.get('error'))

    @app.get('/localidades')
    def locations():
        return jsonify(search(root / 'catalog.sqlite', request.args.get('q', '')))

    @app.post('/calcular')
    def calculate():
        try:
            name = request.form.get('name', '').strip()
            if not name:
                raise ValueError('Informe o nome de preferência')
            mode = request.form.get('time_certainty', 'exact')
            if mode not in ('exact', 'approximate', 'unknown'):
                raise ValueError('Escolha o grau de certeza do horário')
            local = datetime.fromisoformat(request.form['birth_date'] + 'T' + ('00:00' if mode == 'unknown' else request.form['birth_time']))
            if request.form.get('manual') == 'yes':
                if request.form.get('manual_confirmed') != 'yes':
                    raise ValueError('Confirme as coordenadas e o fuso da localidade manual')
                location = {'name': request.form.get('manual_name', '').strip(), 'region': request.form.get('manual_region', '').strip(),
                            'country': request.form.get('manual_country', '').strip(), 'latitude': float(request.form['manual_latitude']),
                            'longitude': float(request.form['manual_longitude']), 'timezone': request.form.get('manual_timezone', '').strip(),
                            'source': 'manual', 'source_version': 'confirmado pelo astrólogo'}
            else:
                location = get_location(root / 'catalog.sqlite', request.form['location_id'])
            selected = request.form.get('selected_utc', '').strip()
            selected_utc = datetime.fromisoformat(selected) if selected else None
            choice = request.form.get('historical_review', '')
            review = None
            if choice == 'iana':
                review = {'kind': 'iana'}
            elif choice == 'correction':
                review = {'kind': 'correction', 'offset_seconds': int(request.form['offset_minutes']) * 60,
                          'source': request.form.get('historical_source', '').strip(),
                          'covers_window': request.form.get('covers_window') == 'yes'}
            doubt = request.form.get('timezone_doubt') == 'yes'
            if mode == 'exact':
                if choice == 'corrections':
                    raise ValueError('Duas regras se aplicam a faixas, não a um horário exato')
                chart = calculate_exact(local, location, root / 'ephe', selected_utc=selected_utc, historical_review=review,
                                        known_timezone_disagreement=doubt)
                birth_label = local.strftime('%d/%m/%Y, %Hh%M')
            else:
                end = (local + timedelta(days=1) if mode == 'unknown' else
                       datetime.fromisoformat((request.form.get('end_date') or request.form['birth_date']) + 'T' + request.form['end_time']))
                if choice == 'corrections':
                    review = split_corrections(request.form, local, end)
                selected_end = request.form.get('selected_end_utc', '').strip()
                chart = calculate_range(local, end, location, root / 'ephe', unknown=mode == 'unknown', selected_start=selected_utc,
                                        selected_end=datetime.fromisoformat(selected_end) if selected_end else None,
                                        historical_review=review, known_timezone_disagreement=doubt)
                birth_label = local.strftime('%d/%m/%Y') + (' · hora desconhecida' if mode == 'unknown' else
                              f" · {local.strftime('%Hh%M')} a {end.strftime('%d/%m/%Y %Hh%M')} (aproximado)")
            appointment = {'name': name, 'birth_label': birth_label,
                           'location_label': ', '.join(filter(None, (location['name'], location['region'], location['country']))),
                           'question': request.form.get('question', '')}
            appointment_id = store.create_appointment(appointment)
            chart_id = store.save_chart(appointment_id, chart)
            return redirect(url_for('edit', chart_id=chart_id))
        except (ValueError, KeyError, OSError, EphemerisError) as exc:
            return render_template('index.html', appointments=store.list_appointments(), error=str(exc)), 400

    @app.get('/mapas/<int:chart_id>')
    def edit(chart_id):
        try:
            saved = store.get_chart(chart_id)
            appointment = store.get_appointment(saved['appointment_id'])
        except KeyError:
            abort(404)
        chart = saved['data']
        dictionary = json.loads((Path(__file__).resolve().parent.parent / 'signs_dictionary.json').read_text(encoding='utf-8'))
        sign_names = {item['id']: item['sign_name_pt'] for item in dictionary['signs']}
        def position_text(longitude):
            longitude %= 360
            minutes = int((longitude % 30) * 60)
            return f"{sign_names[sign_for_longitude(longitude)]} {minutes // 60}°{minutes % 60:02d}′"
        positions = []
        for key, _, label in POINT_LABELS:
            value = chart['points'].get(key)
            if not value:
                continue
            if value['longitude'] is None:
                sign = sign_names[value['sign']] if value['sign'] else ' / '.join(sign_names[item] for item in value['possible_signs'])
                if key in ('north_node', 'south_node') and chart.get('uncertainty'):
                    sign = 'Pendente (amostras: ' + sign + ')'
                span = position_text(value['range']['minimum']) + ' a ' + position_text(value['range']['maximum'])
                positions.append((label, sign, None, None, span))
            else:
                positions.append((label, sign_names[value['sign']], int((value['longitude'] % 30) * 60), value['retrograde'], None))
        house_ranges = [position_text(item['minimum']) + ' a ' + position_text(item['maximum'])
                        for item in chart.get('house_ranges') or []]
        scores = element_score({key: value['sign'] for key, value in chart['points'].items() if value})
        point_names = {key: label for key, _, label in POINT_LABELS}
        pending_labels = [point_names[key] for key in scores['pending']]
        latest = store.latest_revision(chart_id)
        data = latest['data'] if latest else None
        if data is None:
            node = chart['points'].get('north_node')
            entry = tikun_for_sign(node['sign']) if node else None
            data = {'comments': [{'title': label, 'text': ''} for key, _, label in POINT_LABELS
                                 if key in ('sun', 'moon', 'ascendant') and chart['points'].get(key)],
                    'tikun': entry['tikun_correction']['spiritual_mission'] if entry else '',
                    'question': appointment['question'], 'answer': ''}
        return render_template('edit.html', chart=chart, chart_id=chart_id, appointment=appointment,
                               revision=data, version=latest['number'] if latest else 0,
                               points=available_blocks(chart),
                               positions=positions, house_ranges=house_ranges, scores=scores, pending_labels=pending_labels,
                               exports=store.list_exports(saved['appointment_id']), error=request.args.get('error'))

    @app.post('/mapas/<int:chart_id>/conferir-fuso')
    def confirm_timezone(chart_id):
        try:
            saved = store.get_chart(chart_id)
            chart = saved['data']
            choice = request.form.get('choice')
            if choice == 'iana':
                review = {'kind': 'iana'}
            elif choice == 'correction':
                review = {'kind': 'correction', 'offset_seconds': int(request.form['offset_minutes']) * 60,
                          'source': request.form.get('historical_source', '').strip()}
            elif choice == 'corrections' and chart.get('uncertainty'):
                review = split_corrections(request.form, datetime.fromisoformat(chart['birth']['local']),
                                           datetime.fromisoformat(chart['birth']['local_end']))
            else:
                raise ValueError('Escolha uma forma de conferir o fuso')
            if chart.get('uncertainty'):
                review['covers_window'] = request.form.get('covers_window') == 'yes'
                start = datetime.fromisoformat(chart['birth']['local'])
                end = datetime.fromisoformat(chart['birth']['local_end'])
                selected_start = datetime.fromisoformat(chart['utc_window']['start'])
                selected_end = datetime.fromisoformat(chart['utc_window']['end_exclusive']) - timedelta(microseconds=1)
                updated = calculate_range(start, end, chart['birth']['location'], root / 'ephe', unknown=chart['uncertainty'] == 'unknown',
                                          selected_start=selected_start, selected_end=selected_end, historical_review=review)
            else:
                updated = calculate_exact(datetime.fromisoformat(chart['birth']['local']), chart['birth']['location'], root / 'ephe',
                                          selected_utc=datetime.fromisoformat(chart['utc']), historical_review=review)
            return redirect(url_for('edit', chart_id=store.save_recalculated_chart(chart_id, updated)))
        except (KeyError, ValueError, OSError, EphemerisError) as exc:
            return redirect(url_for('edit', chart_id=chart_id, error=str(exc)))

    @app.post('/mapas/<int:chart_id>/revisar')
    def review(chart_id):
        try:
            saved = store.get_chart(chart_id)
            appointment = store.get_appointment(saved['appointment_id'])
            available = dict(available_blocks(saved['data']))
            selected = request.form.getlist('points')
            if any(key not in available for key in selected):
                abort(400)
            data = {'comments': [{'title': available[key], 'text': request.form.get('comment_' + key, '')} for key in selected],
                    'tikun': request.form.get('tikun', ''), 'question': request.form.get('question', ''),
                    'answer': request.form.get('answer', '')}
            revision_id, _ = store.save_revision(chart_id, data, int(request.form['version']))
            _, document = render_revision(saved['data'], appointment, data)
            return render_template('review.html', chart_id=chart_id, revision_id=revision_id, pages=len(document.pages),
                                   pending=saved['data']['birth']['historical_review_required'])
        except (KeyError, ValueError, RevisionConflict) as exc:
            return redirect(url_for('edit', chart_id=chart_id, error=str(exc)))

    @app.get('/revisoes/<int:revision_id>/previa')
    def preview(revision_id):
        try:
            revision = store.get_revision(revision_id)
            saved = store.get_chart(revision['chart_id'])
            html, _ = render_revision(saved['data'], store.get_appointment(saved['appointment_id']), revision['data'])
            return html
        except KeyError:
            abort(404)

    @app.post('/revisoes/<int:revision_id>/exportar')
    def export(revision_id):
        try:
            revision = store.get_revision(revision_id)
            saved = store.get_chart(revision['chart_id'])
            pdf = export_revision(saved['data'], store.get_appointment(saved['appointment_id']), revision['data'])
            export_id = store.save_export(revision_id, '1', pdf)
            return redirect(url_for('download', export_id=export_id))
        except (KeyError, PageLimitError, ValueError) as exc:
            return str(exc), 400

    @app.get('/pdfs/<int:export_id>')
    def download(export_id):
        try:
            pdf = store.get_export(export_id)['pdf']
        except KeyError:
            abort(404)
        return send_file(BytesIO(pdf), mimetype='application/pdf', as_attachment=True, download_name=f'relatorio-{export_id}.pdf')

    @app.get('/mapas/<int:chart_id>/astrocartografia')
    def astrocartography(chart_id):
        try:
            saved = store.get_chart(chart_id)
            appointment = store.get_appointment(saved['appointment_id'])
        except KeyError:
            abort(404)
        chart = saved['data']
        if chart.get('uncertainty'):
            return (
                render_template(
                    'edit.html',
                    chart=chart,
                    chart_id=chart_id,
                    appointment=appointment,
                    revision={'comments': [], 'tikun': '', 'question': appointment.get('question', ''), 'answer': ''},
                    version=0,
                    points=available_blocks(chart),
                    positions=[],
                    house_ranges=[],
                    scores=element_score({key: value['sign'] for key, value in chart['points'].items() if value}),
                    pending_labels=[],
                    exports=store.list_exports(saved['appointment_id']),
                    error='A astrocartografia exige horário exato de nascimento.',
                ),
                400,
            )

        draft_id_param = request.args.get('draft_id', '').strip()
        active_draft = None
        if draft_id_param:
            try:
                active_draft = store.get_astrocartography_draft(int(draft_id_param))
            except (ValueError, KeyError):
                abort(404)
            if active_draft['chart_id'] != chart_id:
                abort(404)

        draft_data = active_draft['data'] if active_draft else {}
        use_draft_defaults = active_draft is not None and request.args.get('filter_applied') != '1'

        method = draft_data.get('method', 'in_mundo') if use_draft_defaults else request.args.get('method', 'in_mundo')
        region = draft_data.get('region', DEFAULT_REGION) if use_draft_defaults else request.args.get('region', DEFAULT_REGION)
        country = (
            (draft_data.get('country') or None)
            if use_draft_defaults
            else (request.args.get('country', '').strip() or None)
        )
        raw_radius = (
            str(draft_data.get('radius_km', DEFAULT_RADIUS_KM))
            if use_draft_defaults
            else request.args.get('radius_km', str(DEFAULT_RADIUS_KM)).strip()
        )
        inspect_location_id = request.args.get('inspect_location_id', '').strip() or None
        raw_bodies = request.args.getlist('bodies')
        if use_draft_defaults:
            selected_bodies = list(draft_data.get('bodies') or DEFAULT_BODIES)
        elif request.args.get('filter_applied') == '1' or 'bodies' in request.args:
            selected_bodies = [item for item in raw_bodies if item]
        else:
            selected_bodies = list(DEFAULT_BODIES)

        if use_draft_defaults:
            relocated_ids = list(draft_data.get('relocated_location_ids') or [])
        else:
            relocated_ids = [item.strip() for item in request.args.getlist('relocated_location_ids') if item.strip()]
        add_relocated_id = request.args.get('add_relocated_id', '').strip()
        if add_relocated_id and add_relocated_id not in relocated_ids:
            relocated_ids.append(add_relocated_id)
        remove_relocated_id = request.args.get('remove_relocated_id', '').strip()
        if remove_relocated_id:
            relocated_ids = [item for item in relocated_ids if item != remove_relocated_id]
        notes = draft_data.get('notes', '') if active_draft else ''

        try:
            validate_region(region)
            try:
                radius_km = int(raw_radius)
            except ValueError as exc:
                raise ValueError('O raio em km deve ser um número inteiro') from exc
            validate_radius_km(radius_km)

            relocated_locations = resolve_relocated_locations(root / 'catalog.sqlite', relocated_ids)
            relocated_ids = [loc['id'] for loc in relocated_locations]

            astro_data = calculate_astrocartography(
                chart,
                root / 'ephe',
                method=method,
                bodies=selected_bodies,
            )
            birth_loc = chart.get('birth', {}).get('location')
            world_svg = render_map_svg(
                astro_data,
                root / 'maps',
                scale='110m',
                birth_point=birth_loc,
                relocated_points=relocated_locations,
                clip_id='map-clip-world',
            )
            regional_svg = render_map_svg(
                astro_data,
                root / 'maps',
                bbox=REGIONS[region]['bbox'],
                scale='50m',
                width=760,
                height=440,
                birth_point=birth_loc,
                relocated_points=relocated_locations,
                title=f"Recorte regional · {REGIONS[region]['label']}",
                clip_id='map-clip-region',
            )
            nearby_cities = find_nearby_cities(
                astro_data,
                root / 'catalog.sqlite',
                radius_km=radius_km,
                country=country,
            )
            inspected_city = None
            if inspect_location_id:
                try:
                    inspected_loc = get_location(root / 'catalog.sqlite', inspect_location_id)
                except KeyError as exc:
                    raise ValueError(f'Localidade não encontrada: {inspect_location_id}') from exc
                inspected_city = {
                    'location': inspected_loc,
                    'lines': inspect_city_lines(astro_data, inspected_loc, limit=10),
                }
            relocated_charts = [
                calculate_relocated_chart(chart, loc, root / 'ephe', astro_data)
                for loc in relocated_locations
            ]
        except (ValueError, EphemerisError, FileNotFoundError) as exc:
            return str(exc), 400

        return render_template(
            'astrocartography.html',
            chart=chart,
            chart_id=chart_id,
            appointment=appointment,
            method=method,
            method_descriptions=METHOD_DESCRIPTIONS,
            all_bodies=ALL_BODIES,
            body_labels=BODY_LABELS,
            selected_bodies=selected_bodies,
            region=region,
            regions=REGIONS,
            radius_km=radius_km,
            country=country or '',
            inspect_location_id=inspect_location_id or '',
            inspected_city=inspected_city,
            nearby_cities=nearby_cities,
            relocated_ids=relocated_ids,
            relocated_charts=relocated_charts,
            max_relocated_cities=MAX_RELOCATED_CITIES,
            conventions=astro_data['conventions'],
            world_svg=world_svg,
            regional_svg=regional_svg,
            draft_id=active_draft['id'] if active_draft else None,
            notes=notes,
            astro_exports=store.list_astrocartography_exports(saved['appointment_id']),
            historical_review_required=bool(chart.get('birth', {}).get('historical_review_required')),
            error=request.args.get('error'),
        )

    @app.post('/mapas/<int:chart_id>/astrocartografia/rascunho')
    def save_astrocartography_draft(chart_id):
        try:
            saved = store.get_chart(chart_id)
        except KeyError:
            abort(404)
        chart = saved['data']
        if chart.get('uncertainty'):
            return 'A astrocartografia exige horário exato de nascimento.', 400

        method = request.form.get('method', 'in_mundo')
        region = request.form.get('region', DEFAULT_REGION)
        bodies = [item for item in request.form.getlist('bodies') if item]
        country = request.form.get('country', '').strip()
        notes = request.form.get('notes', '')
        raw_radius = request.form.get('radius_km', str(DEFAULT_RADIUS_KM)).strip()
        relocated_ids = [item.strip() for item in request.form.getlist('relocated_location_ids') if item.strip()]

        try:
            validate_region(region)
            try:
                radius_km = int(raw_radius)
            except ValueError as exc:
                raise ValueError('O raio em km deve ser um número inteiro') from exc
            validate_radius_km(radius_km)
            calculate_astrocartography(chart, root / 'ephe', method=method, bodies=bodies)
            relocated_locations = resolve_relocated_locations(root / 'catalog.sqlite', relocated_ids)
            draft_payload = {
                'method': method,
                'region': region,
                'bodies': bodies,
                'radius_km': radius_km,
                'country': country,
                'relocated_location_ids': [loc['id'] for loc in relocated_locations],
                'notes': notes,
            }
            draft_id = store.save_astrocartography_draft(chart_id, draft_payload)
        except (ValueError, EphemerisError) as exc:
            return str(exc), 400

        return redirect(url_for('astrocartography', chart_id=chart_id, draft_id=draft_id))

    @app.get('/astrocartografia/<int:draft_id>/previa')
    def preview_astrocartography(draft_id):
        try:
            draft = store.get_astrocartography_draft(draft_id)
            saved = store.get_chart(draft['chart_id'])
            appointment = store.get_appointment(saved['appointment_id'])
        except KeyError:
            abort(404)
        try:
            html, _ = render_astrocartography_pdf(
                saved['data'],
                appointment,
                draft['data'],
                root / 'maps',
                root / 'catalog.sqlite',
                root / 'ephe',
            )
            return html
        except (ValueError, EphemerisError, FileNotFoundError) as exc:
            return str(exc), 400

    @app.post('/astrocartografia/<int:draft_id>/exportar')
    def export_astrocartography(draft_id):
        try:
            draft = store.get_astrocartography_draft(draft_id)
            saved = store.get_chart(draft['chart_id'])
            appointment = store.get_appointment(saved['appointment_id'])
        except KeyError:
            abort(404)
        try:
            pdf = export_astrocartography_pdf(
                saved['data'],
                appointment,
                draft['data'],
                root / 'maps',
                root / 'catalog.sqlite',
                root / 'ephe',
            )
            export_id = store.save_astrocartography_export(draft_id, '1', pdf)
            return redirect(url_for('download_astrocartography', export_id=export_id))
        except (ValueError, EphemerisError, FileNotFoundError) as exc:
            return str(exc), 400

    @app.get('/astrocartografia/pdfs/<int:export_id>')
    def download_astrocartography(export_id):
        try:
            pdf = store.get_astrocartography_export(export_id)['pdf']
        except KeyError:
            abort(404)
        return send_file(
            BytesIO(pdf),
            mimetype='application/pdf',
            as_attachment=True,
            download_name=f'astrocartografia-{export_id}.pdf',
        )

    return app


if __name__ == '__main__':
    import logging
    logging.getLogger('werkzeug').disabled = True
    create_app().run(host='127.0.0.1', port=8765, debug=False)
