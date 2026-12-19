"""Metodologia em 3 etapas, matriz de objetivos, contexto natal e guias de astrocartografia."""

from portal.astrocartography import (
    ALL_BODIES,
    ANGLE_LABELS,
    BODY_LABELS,
    MAX_RELOCATED_CITIES,
    format_degree_pt,
)
from portal.glyphs import PLANET_CODEPOINTS

ENERGY_PROFILES = {
    'fluxo': {
        'id': 'fluxo',
        'label': 'Lazer',
        'description': 'Facilidade, fluidez, prazer, expansão e receptividade.',
        'goal_guide': (
            'Ritmo mais leve e fluido: favorece viver este tema com prazer, '
            'abertura e menos atrito — ótimo para viagens ou experiências mais suaves.'
        ),
    },
    'construcao': {
        'id': 'construcao',
        'label': 'Trabalho',
        'description': 'Foco, disciplina, iniciativa, estrutura e conquistas com esforço consciente.',
        'goal_guide': (
            'Ritmo de foco e construção: pede disciplina e ação prática, mas '
            'entrega estrutura e resultados sólidos — ótimo para temporadas e projetos.'
        ),
    },
    'transformacao': {
        'id': 'transformacao',
        'label': 'Transformação',
        'description': 'Reinvenção, profundidade psicológica, libertação de padrões e direção evolutiva.',
        'goal_guide': (
            'Ritmo intenso e profundo: traz viradas, reinvenção e amadurecimento — '
            'vale avaliar bem o seu momento antes de escolher para moradia.'
        ),
    },
}

HORIZONS = {
    'viagem': {
        'id': 'viagem',
        'label': 'Viagem curta',
        'short_label': 'Viagem',
        'description': 'Dias a semanas: ideal para experiência, vitalidade, inspiração ou prazer.',
    },
    'temporada': {
        'id': 'temporada',
        'label': 'Temporada / Projeto',
        'short_label': 'Temporada',
        'description': 'Meses a 2 anos: excelente para Trabalho ou Transformação ligadas a uma meta.',
    },
    'moradia': {
        'id': 'moradia',
        'label': 'Moradia definitiva',
        'short_label': 'Moradia',
        'description': 'Longo prazo: pede equilíbrio emocional e prático validado nas 3 etapas.',
    },
}

ANGLE_CLIENT_LABELS = {
    'MC': 'Carreira e Imagem Pública',
    'IC': 'Lar e Raízes',
    'ASC': 'Identidade e Vitalidade',
    'DSC': 'Relações e Parcerias',
}

ANGLE_CLIENT_SHORT = {
    'MC': 'Carreira',
    'IC': 'Lar e Raízes',
    'ASC': 'Identidade',
    'DSC': 'Relações',
}

BODY_DEFAULT_PROFILE = {
    'sun': 'fluxo',
    'moon': 'fluxo',
    'venus': 'fluxo',
    'jupiter': 'fluxo',
    'mercury': 'construcao',
    'mars': 'construcao',
    'saturn': 'construcao',
    'uranus': 'transformacao',
    'neptune': 'transformacao',
    'pluto': 'transformacao',
    'north_node': 'transformacao',
    'south_node': 'transformacao',
}

GOALS = [
    {
        'id': 'carreira',
        'label': 'Carreira e Reconhecimento',
        'short_label': 'Carreira',
        'primary_angles': ['MC'],
        'secondary_angles': ['ASC'],
        'summary': 'Vocação, liderança, imagem pública e realizações profissionais visíveis.',
        'profiles': {
            'fluxo': [('sun', 'MC'), ('jupiter', 'MC'), ('venus', 'MC')],
            'construcao': [('saturn', 'MC'), ('mars', 'MC'), ('mercury', 'MC')],
            'transformacao': [('pluto', 'MC'), ('uranus', 'MC'), ('north_node', 'MC'), ('neptune', 'MC')],
        },
    },
    {
        'id': 'prosperidade',
        'label': 'Prosperidade e Negócios',
        'short_label': 'Prosperidade',
        'primary_angles': ['MC', 'ASC'],
        'secondary_angles': [],
        'summary': 'Expansão material, negócios, patrimônio sólido e circulação financeira.',
        'profiles': {
            'fluxo': [('jupiter', 'MC'), ('jupiter', 'ASC'), ('venus', 'MC'), ('sun', 'MC')],
            'construcao': [('saturn', 'MC'), ('mercury', 'MC'), ('mars', 'MC')],
            'transformacao': [('pluto', 'MC'), ('north_node', 'MC')],
        },
    },
    {
        'id': 'amor',
        'label': 'Amor, Romance e Parcerias',
        'short_label': 'Amor e Parcerias',
        'primary_angles': ['DSC'],
        'secondary_angles': ['ASC'],
        'summary': 'Relacionamentos afetivos, afinidades, sócios e encontros marcantes.',
        'profiles': {
            'fluxo': [('venus', 'DSC'), ('moon', 'DSC'), ('sun', 'DSC'), ('jupiter', 'DSC')],
            'construcao': [('saturn', 'DSC'), ('mercury', 'DSC'), ('mars', 'DSC')],
            'transformacao': [('north_node', 'DSC'), ('pluto', 'DSC'), ('neptune', 'DSC'), ('uranus', 'DSC')],
        },
    },
    {
        'id': 'lar',
        'label': 'Lar, Paz e Pertencimento',
        'short_label': 'Lar e Paz',
        'primary_angles': ['IC'],
        'secondary_angles': [],
        'summary': 'Vida íntima, família, segurança emocional, raízes e descanso.',
        'profiles': {
            'fluxo': [('moon', 'IC'), ('venus', 'IC'), ('jupiter', 'IC'), ('sun', 'IC')],
            'construcao': [('saturn', 'IC'), ('mercury', 'IC')],
            'transformacao': [('neptune', 'IC'), ('pluto', 'IC'), ('uranus', 'IC'), ('north_node', 'IC')],
        },
    },
    {
        'id': 'vitalidade',
        'label': 'Vitalidade, Autoestima e Presença',
        'short_label': 'Vitalidade',
        'primary_angles': ['ASC'],
        'secondary_angles': [],
        'summary': 'Energia física, confiança, autenticidade e presença no mundo.',
        'profiles': {
            'fluxo': [('sun', 'ASC'), ('jupiter', 'ASC'), ('venus', 'ASC'), ('moon', 'ASC')],
            'construcao': [('mars', 'ASC'), ('saturn', 'ASC'), ('mercury', 'ASC')],
            'transformacao': [('uranus', 'ASC'), ('pluto', 'ASC'), ('north_node', 'ASC')],
        },
    },
    {
        'id': 'estudos',
        'label': 'Estudos, Escrita e Networking',
        'short_label': 'Estudos e Contatos',
        'primary_angles': ['ASC', 'MC', 'IC'],
        'secondary_angles': [],
        'summary': 'Aprendizado, escrita, pesquisa, comunicação e novas conexões intelectuais.',
        'profiles': {
            'fluxo': [('mercury', 'ASC'), ('mercury', 'MC'), ('jupiter', 'ASC'), ('jupiter', 'MC')],
            'construcao': [('mercury', 'IC'), ('saturn', 'MC'), ('saturn', 'ASC')],
            'transformacao': [('uranus', 'ASC'), ('uranus', 'MC'), ('neptune', 'ASC'), ('neptune', 'IC')],
        },
    },
    {
        'id': 'proposito',
        'label': 'Propósito, Cura e Reinvenção',
        'short_label': 'Propósito',
        'primary_angles': ['ASC', 'IC', 'MC'],
        'secondary_angles': ['DSC'],
        'summary': 'Viradas de chave, crescimento evolutivo, resgate de talentos e novos rumos.',
        'profiles': {
            'fluxo': [('sun', 'ASC'), ('jupiter', 'ASC'), ('jupiter', 'IC'), ('moon', 'IC')],
            'construcao': [('saturn', 'IC'), ('saturn', 'ASC')],
            'transformacao': [
                ('north_node', 'MC'),
                ('north_node', 'IC'),
                ('north_node', 'ASC'),
                ('north_node', 'DSC'),
                ('pluto', 'ASC'),
                ('pluto', 'IC'),
                ('uranus', 'ASC'),
                ('neptune', 'IC'),
                ('neptune', 'ASC'),
                ('south_node', 'MC'),
                ('south_node', 'IC'),
                ('south_node', 'ASC'),
                ('south_node', 'DSC'),
            ],
        },
    },
]

GOALS_BY_ID = {item['id']: item for item in GOALS}

ASPECT_LABELS_PT = {
    'conjunction': 'Conjunção',
    'sextile': 'Sextil',
    'square': 'Quadratura',
    'trine': 'Trígono',
    'opposition': 'Oposição',
}

ASPECT_GLYPHS = {
    'conjunction': '☌',
    'sextile': '⚹',
    'square': '□',
    'trine': '△',
    'opposition': '☍',
}

TENSE_ASPECTS = {'square', 'opposition'}

HIGHLIGHT_PLANETS = (
    'sun',
    'moon',
    'mercury',
    'venus',
    'mars',
    'jupiter',
    'saturn',
    'uranus',
    'neptune',
    'pluto',
)

PERSONAL_PLANETS = {'sun', 'moon', 'mercury', 'venus', 'mars'}
BENEFIC_CONJUNCTION_BODIES = {'sun', 'moon', 'venus', 'jupiter', 'mercury'}
INTENSE_CONJUNCTION_BODIES = {'saturn', 'mars', 'pluto'}
FEMININE_BODIES = {'moon', 'venus'}

POSITIVE_BODY_RANK = {
    'venus': 0,
    'jupiter': 1,
    'moon': 2,
    'sun': 3,
    'mercury': 4,
    'mars': 5,
    'saturn': 6,
    'uranus': 7,
    'neptune': 8,
    'pluto': 9,
}

PAIR_ORDER_RANK = {
    'sun': 0,
    'moon': 1,
    'venus': 2,
    'mercury': 3,
    'mars': 4,
    'jupiter': 5,
    'saturn': 6,
    'uranus': 7,
    'neptune': 8,
    'pluto': 9,
}

CLIENT_ASTRO_GLOSSARY = [
    {
        'group': 'Planetas Pessoais e Sociais',
        'items': [
            {
                'body': 'sun',
                'label': 'Sol',
                'profile': 'fluxo',
                'text': 'Brilho pessoal, confiança, vitalidade, liderança e sensação de estar no lugar certo.',
            },
            {
                'body': 'moon',
                'label': 'Lua',
                'profile': 'fluxo',
                'text': 'Acolhimento, emoções, intuição, vida familiar e a sensação genuína de estar em casa.',
            },
            {
                'body': 'mercury',
                'label': 'Mercúrio',
                'profile': 'construcao',
                'text': 'Comunicação, estudos, escrita, ideias ágeis, comércio e boas conversas.',
            },
            {
                'body': 'venus',
                'label': 'Vênus',
                'profile': 'fluxo',
                'text': 'Afeto, beleza, prazer, harmonia, boas alianças e facilidade social.',
            },
            {
                'body': 'mars',
                'label': 'Marte',
                'profile': 'construcao',
                'text': 'Coragem, iniciativa, energia física, espírito empreendedor e ação direta.',
            },
            {
                'body': 'jupiter',
                'label': 'Júpiter',
                'profile': 'fluxo',
                'text': 'Expansão, oportunidades, otimismo, aprendizados amplos e prosperidade.',
            },
            {
                'body': 'saturn',
                'label': 'Saturno',
                'profile': 'construcao',
                'text': 'Estrutura, maturidade, responsabilidade e conquistas duradouras construídas passo a passo.',
            },
        ],
    },
    {
        'group': 'Planetas de Transformação e Inspiração',
        'items': [
            {
                'body': 'uranus',
                'label': 'Urano',
                'profile': 'transformacao',
                'text': 'Liberdade, originalidade, inovação, quebras de rotina e vontade de se reinventar.',
            },
            {
                'body': 'neptune',
                'label': 'Netuno',
                'profile': 'transformacao',
                'text': 'Sensibilidade, arte, imaginação, espiritualidade e conexão sutil (pede clareza prática em acordos materiais).',
            },
            {
                'body': 'pluto',
                'label': 'Plutão',
                'profile': 'transformacao',
                'text': 'Profundidade, poder pessoal, cura emocional e renascimento em fases de grande mudança.',
            },
        ],
    },
    {
        'group': 'Os Nodos Lunares (Direção e Memória)',
        'items': [
            {
                'body': 'north_node',
                'label': 'Nodo Norte (Propósito e Futuro)',
                'profile': 'transformacao',
                'text': 'Indica lugares que impulsionam seu crescimento, trazem novidades importantes e despertam a sensação de dar o próximo passo.',
            },
            {
                'body': 'south_node',
                'label': 'Nodo Sul (Familiaridade e Talentos Inatos)',
                'profile': 'transformacao',
                'text': 'Indica lugares com sensação imediata de familiaridade, ótimos para reconhecer talentos dominados e recarregar forças, evitando repetir hábitos antigos.',
            },
        ],
    },
]

ANGULAR_LINES_GUIDE = [
    {
        'code': 'MC',
        'name': 'Meio do Céu (MC)',
        'house': 'Casa 10 · Angular',
        'headline': 'Carreira, trabalho, ações no mundo, reputação e imagem pública',
        'summary': (
            'Representa sua vocação, realizações profissionais, reconhecimento e como suas ações '
            'ganham visibilidade pública. É a linha principal para metas de carreira, autoridade e projetos externos.'
        ),
    },
    {
        'code': 'ASC',
        'name': 'Ascendente (ASC)',
        'house': 'Casa 1 · Angular',
        'headline': 'Corpo físico, expressão pessoal, caráter, aparência e atitudes',
        'summary': (
            'Ativa diretamente quem você é no dia a dia: vitalidade, corpo físico, postura, aparência '
            'e a forma espontânea como você se expressa e se posiciona diante da vida.'
        ),
    },
    {
        'code': 'IC',
        'name': 'Fundo do Céu (IC)',
        'house': 'Casa 4 · Angular',
        'headline': 'Casa, imóveis, família, pais, raízes e vida privada',
        'summary': (
            'Fala do seu mundo íntimo, do lar, de imóveis e patrimônio familiar, da relação com pais e '
            'origens, e da sensação de pertencimento e segurança emocional.'
        ),
    },
    {
        'code': 'DSC',
        'name': 'Descendente (DSC)',
        'house': 'Casa 7 · Angular',
        'headline': 'Parcerias, relacionamentos, casamento, negócios e comunicação com o outro',
        'summary': (
            'Rege encontros marcantes, vida afetiva, casamento, sócios, clientes e acordos com outras '
            'pessoas — tudo o que envolve troca direta e parceria com o outro.'
        ),
    },
]

RELOCATION_MECHANISM_GUIDE = {
    'title': 'Você não muda quem é — muda quais áreas da vida ficam em foco',
    'summary': (
        'Quem decide viajar ou mudar de cidade quase sempre busca uma virada: renovar a energia, '
        'destravar um objetivo ou ver a vida se mover de outro jeito. A astrocartografia parte de '
        'uma verdade simples e honesta: nenhum lugar muda quem você é. Seus planetas continuam nos '
        'mesmos signos, graus e com os mesmos aspectos do seu Mapa Natal — você leva a sua essência '
        'para onde for.'
    ),
    'detail': (
        'O que muda são as circunstâncias externas, o olhar que você lança sobre as coisas e quais '
        'áreas da sua vida ganham protagonismo. Na prática, o anel externo das 12 casas gira conforme '
        'a nova latitude e longitude, reposicionando os 4 ângulos (Ascendente, Meio do Céu, Fundo do '
        'Céu e Descendente) e colocando diferentes potenciais seus em destaque naquele destino.'
    ),
}

ASTROLOGER_GUIDE = {
    'angular_lines': ANGULAR_LINES_GUIDE,
    'relocation_mechanism': RELOCATION_MECHANISM_GUIDE,
    'layers': [
        {
            'number': 1,
            'title': 'Mapa Natal e Intenção',
            'question': (
                'Com a pergunta do cliente em mente, quais planetas têm aspectos mais fluentes ou '
                'desafiadores e em quais eixos (MC, IC, ASC, DSC) vale a pena destacá-los?'
            ),
            'tool': 'Mapa Natal (Seita, casas e aspectos principais)',
            'when': 'Sempre (ponto de partida antes de olhar o mapa)',
        },
        {
            'number': 2,
            'title': 'Mapa Astrocartográfico (Linhas, Parans e Seleção)',
            'question': (
                'Onde passam as linhas buscadas (ex.: Lua no MC, Vênus no DSC), há parans ou '
                'zênites ativos naquela latitude e quais 1 a 4 cidades merecem ir para relocação?'
            ),
            'tool': 'Mapa Interativo (Filtro por Objetivo + Inspetor de Linhas/Parans) e Radar de Cidades',
            'when': 'Sempre (exploração e triagem de cidades candidatas)',
        },
        {
            'number': 3,
            'title': 'Mapas Relocados (Validação Final)',
            'question': (
                'Nas cidades escolhidas, onde caem o Ascendente, as casas e os demais planetas — '
                'o conjunto do mapa relocado faz sentido para o objetivo do cliente?'
            ),
            'tool': 'Mapas Relocados (comparação de até 4 cidades)',
            'when': 'Validação final antes de fechar a recomendação',
        },
    ],
    'orbs': [
        ('Até 250 km (~2°)', 'Influência intensa — núcleo de impacto máximo, assinatura nítida e imediata.'),
        ('250 a 500 km (~4°)', 'Influência média — faixa equilibrada, clara e perceptível.'),
        ('500 a 750 km (~6°)', 'Influência fraca — atua de forma suave como pano de fundo.'),
        ('750 a 1000 km (~8°)', 'Influência muito fraca — limite máximo de atuação (linhas acima de 1000 km não são exibidas).'),
    ],
    'nodes': [
        {
            'label': 'Nodo Norte (MC, IC, ASC, DSC)',
            'summary': 'Crescimento evolutivo, novos caminhos e encontros marcantes. No MC: alinhamento vocacional; no IC: novo conceito de lar; no ASC: nova identidade autêntica; no DSC: conexões que impulsionam o futuro.',
        },
        {
            'label': 'Nodo Sul (MC, IC, ASC, DSC)',
            'summary': 'Sensação de familiaridade, memória e talentos já dominados. Traz conforto e reconhecimento espontâneo; em estadias longas, observe se há evolução ou repetição de padrões antigos.',
        },
    ],
    'neutral_language': {
        'avoid': 'Essa linha é ruim / perigosa / fuja dessa cidade.',
        'prefer': 'Esta cidade ativa uma energia de Trabalho (ou Transformação): excelente se o seu momento pede foco, reestruturação e amadurecimento, mas menos indicada se o objetivo principal agora for leveza e descanso.',
    },
}


def profile_for_line(body, angle, goal_id=None):
    """Retorna o perfil energético neutro (Lazer, Trabalho ou Transformação) de uma linha."""
    if goal_id and goal_id in GOALS_BY_ID:
        goal = GOALS_BY_ID[goal_id]
        for profile_id, pairs in goal['profiles'].items():
            if (body, angle) in pairs:
                return ENERGY_PROFILES[profile_id]
    profile_id = BODY_DEFAULT_PROFILE.get(body, 'construcao')
    return ENERGY_PROFILES[profile_id]


def human_line_label(body, angle, goal_id=None):
    """Formata o nome de uma linha em linguagem humana (ex.: Júpiter · Carreira (Lazer))."""
    body_label = BODY_LABELS.get(body, body)
    scenario = ANGLE_CLIENT_SHORT.get(angle, ANGLE_LABELS.get(angle, angle))
    profile = profile_for_line(body, angle, goal_id=goal_id)
    return f'{body_label} · {scenario} ({profile["label"]})'


def serialize_goals_for_client():
    """Serializa a matriz de objetivos para uso em JS no Estúdio e na Visão do Cliente."""
    serialized = []
    for goal in GOALS:
        lines = []
        profiles_payload = {}
        for profile_id, pairs in goal['profiles'].items():
            items = [
                {
                    'body': body,
                    'angle': angle,
                    'key': f'{body}:{angle}',
                    'profile': profile_id,
                    'profile_label': ENERGY_PROFILES[profile_id]['label'],
                    'label': f'{BODY_LABELS.get(body, body)} · {angle}',
                    'human_label': human_line_label(body, angle, goal_id=goal['id']),
                }
                for body, angle in pairs
            ]
            profiles_payload[profile_id] = items
            lines.extend(items)
        serialized.append({
            'id': goal['id'],
            'label': goal['label'],
            'short_label': goal['short_label'],
            'primary_angles': goal['primary_angles'],
            'secondary_angles': goal['secondary_angles'],
            'summary': goal['summary'],
            'profiles': profiles_payload,
            'lines': lines,
        })
    return serialized


def _house_for_longitude(longitude, houses):
    """Determina em qual casa Placidus (1 a 12) uma longitude eclíptica se encontra."""
    if not houses or len(houses) != 12:
        return None
    lon = float(longitude) % 360.0
    for idx in range(12):
        start = float(houses[idx]) % 360.0
        end = float(houses[(idx + 1) % 12]) % 360.0
        span = (end - start) % 360.0
        offset = (lon - start) % 360.0
        if offset < span:
            return idx + 1
    return 1


def _planet_symbol(body_key):
    codepoint = PLANET_CODEPOINTS.get(body_key)
    return chr(codepoint) if codepoint else ''


def _build_natal_highlights(by_body, raw_aspects, favored_bodies):
    """Sintetiza pontos positivos (linhas favoráveis) e pontos de atenção (tensões natais)."""
    positives = []
    fallback_positives = []

    for body_key in HIGHLIGHT_PLANETS:
        entry = by_body.get(body_key)
        if not entry:
            continue
        body_aspects = entry.get('aspects') or []
        tense = [
            asp for asp in body_aspects
            if asp['type'] in TENSE_ASPECTS
            and asp['other'] in HIGHLIGHT_PLANETS
        ]
        hard_conj = [
            asp for asp in body_aspects
            if asp['type'] == 'conjunction'
            and asp['other'] in INTENSE_CONJUNCTION_BODIES
            and asp['other'] != body_key
            and asp['orb'] <= 5.0
        ]
        supportive = [
            asp for asp in body_aspects
            if asp['other'] in HIGHLIGHT_PLANETS
            and (
                asp['type'] in ('trine', 'sextile')
                or (
                    asp['type'] == 'conjunction'
                    and asp['other'] in BENEFIC_CONJUNCTION_BODIES
                    and not (
                        body_key in INTENSE_CONJUNCTION_BODIES
                        and asp['other'] in PERSONAL_PLANETS
                        and asp['orb'] <= 5.0
                    )
                )
            )
        ]
        supportive.sort(key=lambda item: (item['type'] != 'conjunction', item['orb']))

        favored = body_key in favored_bodies
        sect_note = (
            'Favorecida pela seita'
            if body_key in FEMININE_BODIES
            else 'Favorecido pela seita'
        ) if favored else ''
        supportive_items = [
            {
                'type': asp['type'],
                'type_label': asp['type_label'],
                'glyph': ASPECT_GLYPHS.get(asp['type'], '•'),
                'other_key': asp['other'],
                'other_label': asp['other_label'],
                'other_symbol': _planet_symbol(asp['other']),
                'orb': asp['orb'],
            }
            for asp in supportive[:2]
        ]
        reasons = []
        if sect_note:
            reasons.append(sect_note)
        for asp in supportive_items:
            reasons.append(
                f"{asp['glyph']} {asp['other_symbol']} ({asp['orb']}°)"
            )

        best_orb = supportive[0]['orb'] if supportive else 9.9
        sort_key = (
            POSITIVE_BODY_RANK.get(body_key, 99),
            not favored,
            -len(supportive),
            best_orb,
        )

        if not tense and not hard_conj and (supportive or favored):
            positives.append((
                sort_key,
                {
                    'key': body_key,
                    'label': entry['label'],
                    'symbol': _planet_symbol(body_key),
                    'house': entry['house'],
                    'favored_by_sect': favored,
                    'sect_note': sect_note,
                    'supportive_aspects': supportive_items,
                    'has_parallel_tension': False,
                    'reasons': reasons,
                    'summary': ' · '.join(reasons),
                },
            ))
        elif supportive and supportive[0]['orb'] <= 4.0:
            fallback_reasons = reasons[:2] + ['com tensão paralela']
            fallback_positives.append((
                sort_key,
                {
                    'key': body_key,
                    'label': entry['label'],
                    'symbol': _planet_symbol(body_key),
                    'house': entry['house'],
                    'favored_by_sect': favored,
                    'sect_note': sect_note,
                    'supportive_aspects': supportive_items[:1] if sect_note else supportive_items[:2],
                    'has_parallel_tension': True,
                    'reasons': fallback_reasons,
                    'summary': ' · '.join(fallback_reasons),
                },
            ))

    positives.sort(key=lambda item: item[0])
    selected_positives = [item[1] for item in positives[:5]]
    if not selected_positives and fallback_positives:
        fallback_positives.sort(key=lambda item: item[0])
        selected_positives = [item[1] for item in fallback_positives[:3]]

    seen_pairs = set()
    attentions = []
    for asp in raw_aspects:
        first = asp.get('first')
        second = asp.get('second')
        asp_type = asp.get('type')
        if first not in HIGHLIGHT_PLANETS or second not in HIGHLIGHT_PLANETS:
            continue
        if first not in by_body or second not in by_body:
            continue
        orb = round(float(asp.get('orb', 0.0)), 1)

        is_tense = asp_type in TENSE_ASPECTS
        is_intense_conj = (
            asp_type == 'conjunction'
            and orb <= 5.0
            and (
                (first in PERSONAL_PLANETS and second in INTENSE_CONJUNCTION_BODIES)
                or (second in PERSONAL_PLANETS and first in INTENSE_CONJUNCTION_BODIES)
            )
        )
        if not is_tense and not is_intense_conj:
            continue

        if PAIR_ORDER_RANK.get(second, 99) < PAIR_ORDER_RANK.get(first, 99):
            first, second = second, first

        pair_id = (first, second, asp_type)
        if pair_id in seen_pairs:
            continue
        seen_pairs.add(pair_id)

        involves_personal = first in PERSONAL_PLANETS or second in PERSONAL_PLANETS
        note = (
            'Conjunção intensa'
            if asp_type == 'conjunction'
            else ASPECT_LABELS_PT.get(asp_type, asp_type)
        )
        attentions.append((
            (
                not involves_personal,
                asp_type == 'conjunction',
                orb,
                PAIR_ORDER_RANK.get(first, 99),
            ),
            {
                'first_key': first,
                'first_label': BODY_LABELS[first],
                'first_symbol': _planet_symbol(first),
                'second_key': second,
                'second_label': BODY_LABELS[second],
                'second_symbol': _planet_symbol(second),
                'type': asp_type,
                'type_label': note,
                'glyph': ASPECT_GLYPHS.get(asp_type, '•'),
                'orb': orb,
            },
        ))

    attentions.sort(key=lambda item: item[0])
    selected_attentions = [item[1] for item in attentions[:6]]

    return {
        'positives': selected_positives,
        'attentions': selected_attentions,
    }


def build_natal_context(chart):
    """Extrai o Cartão de Contexto Natal (Etapa 1): Seita, casas e aspectos principais."""
    points = chart.get('points') or {}
    houses = chart.get('houses')
    raw_aspects = chart.get('aspects') or []

    sun = points.get('sun')
    sun_house = _house_for_longitude(sun['longitude'], houses) if (sun and houses) else None

    is_diurnal = None
    if sun_house is not None:
        is_diurnal = sun_house >= 7
    elif sun and points.get('ascendant'):
        asc_lon = float(points['ascendant']['longitude']) % 360.0
        rel = (float(sun['longitude']) - asc_lon) % 360.0
        is_diurnal = rel >= 180.0

    if is_diurnal is True:
        sect = 'diurnal'
        sect_label = 'Mapa Diurno'
        sect_summary = (
            'Sol acima do horizonte (Casas 7 a 12): Júpiter tende a expressar seu melhor potencial '
            'de expansão; Saturno tende a agir de forma mais estruturante do que Marte.'
        )
        sect_lead = (
            f"{_planet_symbol('sun')} Sol acima do horizonte (Casas 7 a 12)"
        )
        sect_planets = [
            {
                'key': 'jupiter',
                'symbol': _planet_symbol('jupiter'),
                'label': BODY_LABELS['jupiter'],
                'tag': 'Principal benéfico',
                'tone': 'positive',
                'text': (
                    'Expressa seu melhor potencial de expansão, fluidez e oportunidades '
                    f"(em destaque mesmo frente a {_planet_symbol('venus')} Vênus)."
                ),
            },
            {
                'key': 'saturn',
                'symbol': _planet_symbol('saturn'),
                'label': BODY_LABELS['saturn'],
                'tag': 'Mais estruturante',
                'tone': 'balanced',
                'text': (
                    'Tende a agir de forma mais construtiva e estável do que '
                    f"{_planet_symbol('mars')} Marte, cujas linhas podem ser mais intensas ou reativas."
                ),
            },
        ]
        favored_bodies = ['jupiter', 'saturn']
    elif is_diurnal is False:
        sect = 'nocturnal'
        sect_label = 'Mapa Noturno'
        sect_summary = (
            'Sol abaixo do horizonte (Casas 1 a 6): Vênus tende a expressar seu melhor potencial '
            'de harmonia e atração; Marte tende a agir de forma mais produtiva do que Saturno.'
        )
        sect_lead = (
            f"{_planet_symbol('sun')} Sol abaixo do horizonte (Casas 1 a 6)"
        )
        sect_planets = [
            {
                'key': 'venus',
                'symbol': _planet_symbol('venus'),
                'label': BODY_LABELS['venus'],
                'tag': 'Principal benéfico',
                'tone': 'positive',
                'text': (
                    'Expressa seu melhor potencial de harmonia, bem-estar e atração '
                    f"(em destaque mesmo frente a {_planet_symbol('jupiter')} Júpiter)."
                ),
            },
            {
                'key': 'mars',
                'symbol': _planet_symbol('mars'),
                'label': BODY_LABELS['mars'],
                'tag': 'Mais produtivo',
                'tone': 'balanced',
                'text': (
                    'Tende a agir de forma mais direcionada e realizadora do que '
                    f"{_planet_symbol('saturn')} Saturno, cujas linhas podem ser mais exigentes ou pesadas."
                ),
            },
        ]
        favored_bodies = ['venus', 'mars']
    else:
        sect = 'unknown'
        sect_label = 'Seita indisponível'
        sect_summary = 'Sem cúspides de casas disponíveis para determinar a seita do mapa natal.'
        sect_lead = sect_summary
        sect_planets = []
        favored_bodies = []

    aspects_by_body = {body: [] for body in ALL_BODIES}
    for asp in raw_aspects:
        first = asp.get('first')
        second = asp.get('second')
        asp_type = asp.get('type')
        orb = round(float(asp.get('orb', 0.0)), 1)
        if first in aspects_by_body and second in BODY_LABELS:
            aspects_by_body[first].append({
                'type': asp_type,
                'type_label': ASPECT_LABELS_PT.get(asp_type, asp_type),
                'other': second,
                'other_label': BODY_LABELS.get(second, second),
                'orb': orb,
                'tense': asp_type in TENSE_ASPECTS,
            })
        if second in aspects_by_body and first in BODY_LABELS:
            aspects_by_body[second].append({
                'type': asp_type,
                'type_label': ASPECT_LABELS_PT.get(asp_type, asp_type),
                'other': first,
                'other_label': BODY_LABELS.get(first, first),
                'orb': orb,
                'tense': asp_type in TENSE_ASPECTS,
            })

    bodies_summary = []
    by_body = {}
    for body_key in ALL_BODIES:
        point = points.get(body_key)
        if not point:
            continue
        house_num = _house_for_longitude(point['longitude'], houses) if houses else None
        body_aspects = sorted(
            aspects_by_body.get(body_key, []),
            key=lambda item: (not item['tense'], item['orb']),
        )
        tense_aspects = [item for item in body_aspects if item['tense']]
        harmonic_aspects = [item for item in body_aspects if not item['tense']]
        sign_formatted = format_degree_pt(point['longitude'])
        retrograde = bool(point.get('retrograde'))
        favored = body_key in favored_bodies

        parts = [f'{BODY_LABELS[body_key]} em {sign_formatted}']
        if house_num:
            parts.append(f'Casa {house_num}')
        if retrograde and body_key not in ('north_node', 'south_node'):
            parts.append('Retrógrado')
        if tense_aspects:
            tense_str = ', '.join(
                f"{item['type_label'].lower()} com {item['other_label']} ({item['orb']}°)"
                for item in tense_aspects[:3]
            )
            parts.append(f'Atenção natal: {tense_str}')
        elif harmonic_aspects:
            harm_str = ', '.join(
                f"{item['type_label'].lower()} com {item['other_label']}"
                for item in harmonic_aspects[:2]
            )
            parts.append(f'Apoio natal: {harm_str}')

        entry = {
            'key': body_key,
            'label': BODY_LABELS[body_key],
            'sign_formatted': sign_formatted,
            'house': house_num,
            'retrograde': retrograde,
            'favored_by_sect': favored,
            'aspects': body_aspects[:6],
            'tense_aspects': tense_aspects[:4],
            'has_tense_aspects': bool(tense_aspects),
            'summary': ' · '.join(parts),
        }
        bodies_summary.append(entry)
        by_body[body_key] = entry

    highlights = _build_natal_highlights(by_body, raw_aspects, favored_bodies)

    return {
        'sect': sect,
        'sect_label': sect_label,
        'sect_summary': sect_summary,
        'sect_lead': sect_lead,
        'sect_planets': sect_planets,
        'sun_house': sun_house,
        'favored_bodies': favored_bodies,
        'bodies': bodies_summary,
        'by_body': by_body,
        'highlights': highlights,
    }


def normalize_curated_cities(raw_items, relocated_ids=None):
    """Normaliza e valida a lista de até MAX_RELOCATED_CITIES cidades curadas."""
    by_id = {}
    ordered_ids = []

    for item in (raw_items or []):
        if not isinstance(item, dict):
            continue
        loc_id = str(item.get('location_id') or '').strip()
        if not loc_id:
            continue
        goal = str(item.get('goal') or 'carreira').strip()
        if goal not in GOALS_BY_ID:
            goal = 'carreira'
        horizon = str(item.get('horizon') or 'moradia').strip()
        if horizon not in HORIZONS:
            horizon = 'moradia'
        note = str(item.get('note') or '').strip()
        if loc_id not in by_id:
            ordered_ids.append(loc_id)
        by_id[loc_id] = {
            'location_id': loc_id,
            'goal': goal,
            'horizon': horizon,
            'note': note,
        }

    if relocated_ids is not None:
        final_ids = []
        for loc_id in relocated_ids:
            clean_id = str(loc_id or '').strip()
            if clean_id and clean_id not in final_ids:
                final_ids.append(clean_id)
        result = []
        for loc_id in final_ids[:MAX_RELOCATED_CITIES]:
            entry = by_id.get(loc_id) or {
                'location_id': loc_id,
                'goal': 'carreira',
                'horizon': 'moradia',
                'note': '',
            }
            result.append(entry)
        return result

    return [by_id[loc_id] for loc_id in ordered_ids[:MAX_RELOCATED_CITIES]]
