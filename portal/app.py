"""Interface local do piloto; não iniciar com endereço público."""

from datetime import datetime
from pathlib import Path
import secrets
import json

from flask import Flask, abort, jsonify, redirect, render_template, request, send_file, session, url_for
from io import BytesIO

from portal.domain import element_score, tikun_for_sign
from portal.locations import get_location, search
from portal.pdf import PageLimitError, export_revision, render_revision
from portal.report import POINT_LABELS
from portal.service import calculate_exact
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
            local = datetime.fromisoformat(request.form['birth_date'] + 'T' + request.form['birth_time'])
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
                          'source': request.form.get('historical_source', '').strip()}
            chart = calculate_exact(local, location, root / 'ephe', selected_utc=selected_utc, historical_review=review,
                                    known_timezone_disagreement=request.form.get('timezone_doubt') == 'yes')
            appointment = {'name': name, 'birth_label': local.strftime('%d/%m/%Y, %Hh%M'),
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
        positions = [(label, sign_names[value['sign']], int((value['longitude'] % 30) * 60), value['retrograde'])
                     for key, _, label in POINT_LABELS if (value := chart['points'].get(key))]
        scores = element_score({key: value['sign'] for key, value in chart['points'].items() if value})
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
                               positions=positions, scores=scores,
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
            else:
                raise ValueError('Escolha uma forma de conferir o fuso')
            updated = calculate_exact(datetime.fromisoformat(chart['birth']['local']), chart['birth']['location'], root / 'ephe',
                                      selected_utc=datetime.fromisoformat(chart['utc']), historical_review=review)
            return redirect(url_for('edit', chart_id=store.save_chart(saved['appointment_id'], updated)))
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

    return app


if __name__ == '__main__':
    import logging
    logging.getLogger('werkzeug').disabled = True
    create_app().run(host='127.0.0.1', port=8765, debug=False)
