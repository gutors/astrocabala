"""Textos interpretativos base de astrocartografia (linhas, zênites e parans)."""

from portal.astrocartography import ANGLE_LABELS, BODY_LABELS
from portal.astrocartography_methodology import (
    ANGLE_CLIENT_LABELS,
    ANGLE_CLIENT_SHORT,
    profile_for_line,
)

BODY_THEMES = {
    'sun': 'identidade, vitalidade, brilho pessoal e protagonismo',
    'moon': 'emoções, pertencimento, acolhimento e vida íntima',
    'mercury': 'comunicação, estudos, trocas intelectuais e circulação',
    'venus': 'afeto, beleza, prazer, harmonia e atração',
    'mars': 'iniciativa, coragem, impulso, ação direta e desafios',
    'jupiter': 'expansão, oportunidades, aprendizado e otimismo',
    'saturn': 'estrutura, responsabilidade, disciplina e amadurecimento',
    'uranus': 'liberdade, mudança, originalidade e rupturas criativas',
    'neptune': 'sensibilidade, espiritualidade, imaginação e inspiração',
    'pluto': 'transformação profunda, poder pessoal e renascimento',
    'north_node': 'propósito evolutivo, novos caminhos e conexões de destino',
    'south_node': 'memórias familiares, padrões conhecidos e talentos inatos',
}

ANGLE_THEMES = {
    'MC': 'na carreira, vocação e imagem pública (Meio do Céu)',
    'IC': 'no lar, nas raízes e na vida privada (Fundo do Céu)',
    'ASC': 'na identidade, presença e expressão pessoal (Ascendente)',
    'DSC': 'nos relacionamentos, parcerias e encontros marcantes (Descendente)',
}

LINE_INTERPRETATIONS = {
    ('sun', 'MC'): (
        'Linha de forte visibilidade profissional e reconhecimento. Favorece liderança, '
        'realização vocacional e destaque público pelo que você cria e representa.'
    ),
    ('sun', 'IC'): (
        'Traz calor, clareza e sensação de propósito à vida doméstica e às raízes. '
        'Bom lugar para fortalecer a autoestima, descansar e construir uma base sólida.'
    ),
    ('sun', 'ASC'): (
        'Realça a vitalidade, a confiança e o magnetismo pessoal. Você tende a se sentir '
        'mais autêntico, disposto e notado simplesmente por estar presente.'
    ),
    ('sun', 'DSC'): (
        'Atrai parcerias luminosas, generosas e estimulantes. O crescimento pessoal acontece '
        'por meio de encontros com pessoas fortes, criativas e expressivas.'
    ),
    ('moon', 'MC'): (
        'Conecta a vocação à sensibilidade, ao cuidado e à resposta emocional do público. '
        'A carreira pode passar por ciclos, pedindo sintonia com o que faz sentido por dentro.'
    ),
    ('moon', 'IC'): (
        'Uma das linhas mais fortes de pertencimento e acolhimento. Desperta sensação de '
        'estar em casa, valorizando família, intimidade e nutrição emocional.'
    ),
    ('moon', 'ASC'): (
        'Aumenta a intuição, a receptividade e a expressão dos sentimentos. O ambiente '
        'toca você mais fundo, favorecendo empatia e conexões humanas verdadeiras.'
    ),
    ('moon', 'DSC'): (
        'Favorece vínculos afetivos profundos, cuidado mútuo e laços quase familiares. '
        'Relacionamentos tendem a ser sensíveis, protetores e emocionalmente marcantes.'
    ),
    ('mercury', 'MC'): (
        'Estimula carreiras ligadas à escrita, ensino, comércio, mídia e articulação de ideias. '
        'Sua voz, clareza mental e capacidade de resolver problemas ganham destaque.'
    ),
    ('mercury', 'IC'): (
        'Traz movimento intelectual para o cotidiano e para o lar. Excelente para estudar, '
        'escrever, pesquisar e manter conversas enriquecedoras no círculo próximo.'
    ),
    ('mercury', 'ASC'): (
        'Ativa a curiosidade, a agilidade mental e a facilidade de se comunicar. '
        'Lugar dinâmico para aprender, circular, fazer contatos e renovar projetos.'
    ),
    ('mercury', 'DSC'): (
        'Atrai pessoas comunicativas, curiosas e estimulantes. Parcerias funcionam melhor '
        'quando há diálogo aberto, troca de ideias e afinidade intelectual.'
    ),
    ('venus', 'MC'): (
        'Favorece reconhecimento social, diplomacia, estética e trabalhos ligados à arte, '
        'beleza ou bem-estar. Tende a suavizar o caminho profissional com boas alianças.'
    ),
    ('venus', 'IC'): (
        'Cria uma atmosfera prazerosa, acolhedora e harmoniosa na vida pessoal e no lar. '
        'Convida a desfrutar da beleza, do conforto e de relações familiares mais leves.'
    ),
    ('venus', 'ASC'): (
        'Realça o charme, a receptividade e o prazer de viver. Facilita amizades, '
        'simpatia imediata e experiências agradáveis no dia a dia.'
    ),
    ('venus', 'DSC'): (
        'Clássica linha de romance, afeto e parcerias harmoniosas. Atrai encontros '
        'prazerosos, colaborações equilibradas e vínculos baseados em afinidade.'
    ),
    ('mars', 'MC'): (
        'Impulsiona ambição, coragem e conquistas por mérito próprio. Ótima para liderar '
        'empreitadas exigentes, desde que haja cuidado para evitar desgastes e disputas.'
    ),
    ('mars', 'IC'): (
        'Agita a vida doméstica e desperta vontade de reformar, agir e defender seu espaço. '
        'Pede canalização construtiva da energia para evitar tensões internas.'
    ),
    ('mars', 'ASC'): (
        'Eleva a energia física, a iniciativa e a assertividade. Estimula independência e '
        'decisões rápidas, mas pede atenção à impaciência e aos impulsos.'
    ),
    ('mars', 'DSC'): (
        'Traz encontros intensos, apaixonados e desafiadores. As relações espelham sua '
        'força e podem gerar tanto grande entusiasmo quanto atritos diretos.'
    ),
    ('jupiter', 'MC'): (
        'Linha de expansão profissional, prestígio e grandes oportunidades. Favorece '
        'crescimento de carreira, estudos superiores, viagens e reconhecimento amplo.'
    ),
    ('jupiter', 'IC'): (
        'Promove abundância, bem-estar e generosidade na vida privada e familiar. '
        'Lugar fértil para construir um lar amplo, seguro e acolhedor.'
    ),
    ('jupiter', 'ASC'): (
        'Amplia o otimismo, a confiança e a abertura para o mundo. Tende a atrair '
        'boas oportunidades, aprendizados e uma sensação de fluidez pessoal.'
    ),
    ('jupiter', 'DSC'): (
        'Favorece parcerias generosas, enriquecedoras e expansivas. Pessoas que você '
        'encontra aqui tendem a abrir portas, ensinar e incentivar seu crescimento.'
    ),
    ('saturn', 'MC'): (
        'Exige seriedade, constância e responsabilidade na carreira, mas constrói '
        'autoridade duradoura. Resultados vêm com disciplina, paciência e comprometimento.'
    ),
    ('saturn', 'IC'): (
        'Convida a estruturar bases sólidas e encarar questões antigas de família ou '
        'segurança material. Pode parecer sóbrio, mas fortalece a maturidade emocional.'
    ),
    ('saturn', 'ASC'): (
        'Traz foco, sobriedade e senso de dever. Ótimo lugar para amadurecer projetos '
        'de longo prazo, cuidando para não assumir cobranças excessivas.'
    ),
    ('saturn', 'DSC'): (
        'Favorece compromissos sérios, leais e duradouros, mas testa a solidez dos '
        'vínculos. Relações aqui pedem clareza de limites e responsabilidade mútua.'
    ),
    ('uranus', 'MC'): (
        'Quebra rotinas profissionais e abre espaço para caminhos originais, tecnologia '
        'ou trabalho independente. Pode trazer viradas inesperadas na carreira.'
    ),
    ('uranus', 'IC'): (
        'Desperta necessidade de liberdade na vida privada e mudanças no conceito de lar. '
        'Difícil manter rotinas rígidas; favorece moradias e estilos de vida alternativos.'
    ),
    ('uranus', 'ASC'): (
        'Estimula autenticidade, reinvenção pessoal e sede de independência. Você tende '
        'a se sentir mais livre para experimentar e sair de padrões antigos.'
    ),
    ('uranus', 'DSC'): (
        'Atrai pessoas originais, livres e imprevisíveis. As parcerias trazem novidades '
        'e estímulo mental, mas exigem espaço e flexibilidade.'
    ),
    ('neptune', 'MC'): (
        'Inspira vocações criativas, artísticas, terapêuticas ou espirituais. Pede clareza '
        'prática nos acordos profissionais para evitar idealizações excessivas.'
    ),
    ('neptune', 'IC'): (
        'Aprofunda a vida interior, os sonhos e a sensibilidade no ambiente doméstico. '
        'Favorece recolhimento, arte e espiritualidade, pedindo atenção a limites práticos.'
    ),
    ('neptune', 'ASC'): (
        'Torna você mais sensível, imaginativo e empático. Excelente para criação artística '
        'e contemplação, mas pede discernimento para não absorver tensões externas.'
    ),
    ('neptune', 'DSC'): (
        'Desperta encontros românticos, poéticos e de forte conexão espiritual. '
        'Convém cultivar clareza e pé no chão para distinguir sintonia real de ilusão.'
    ),
    ('pluto', 'MC'): (
        'Intensifica a busca por propósito profundo e transformação na carreira. Pode '
        'trazer grande poder de realização, junto a processos intensos de renovação pública.'
    ),
    ('pluto', 'IC'): (
        'Mobiliza transformações profundas nas raízes, na vida íntima e na história '
        'emocional. Lugar de cura intensa e reconstrução interior.'
    ),
    ('pluto', 'ASC'): (
        'Amplia a presença magnética e a força de vontade. A vivência neste local costuma '
        'ser marcante, promovendo mudanças profundas na identidade.'
    ),
    ('pluto', 'DSC'): (
        'Atrai vínculos intensos e transformadores, que revelam camadas profundas da '
        'psique. As relações pedem transparência e equilíbrio de poder.'
    ),
    ('north_node', 'MC'): (
        'Aponta direção de crescimento e propósito na vida profissional e pública. '
        'Oportunidades aqui tendem a alinhar sua vocação com o próximo passo evolutivo.'
    ),
    ('north_node', 'IC'): (
        'Convida a construir novas raízes e um sentido de lar alinhado ao seu futuro, '
        'superando padrões herdados que já cumpriram seu papel.'
    ),
    ('north_node', 'ASC'): (
        'Favorece o desenvolvimento de novas atitudes e da autenticidade pessoal. '
        'Estar aqui impulsiona você a assumir quem está se tornando.'
    ),
    ('north_node', 'DSC'): (
        'Atrai encontros significativos e parcerias que impulsionam sua evolução. '
        'Pessoas chave podem aparecer como catalisadores de novos ciclos.'
    ),
    ('south_node', 'MC'): (
        'Reativa habilidades profissionais já dominadas e papéis públicos familiares. '
        'Bom para usar talentos prontos, evitando apenas repetir ciclos estagnados.'
    ),
    ('south_node', 'IC'): (
        'Traz forte sensação de familiaridade com o ambiente e memórias profundas. '
        'Útil para reconexão com a própria história, cuidando para não se prender ao passado.'
    ),
    ('south_node', 'ASC'): (
        'Faz emergir traços naturais e hábitos bem conhecidos. Pode ser confortável, '
        'mas convida a equilibrar zona de conforto com novos estímulos.'
    ),
    ('south_node', 'DSC'): (
        'Traz encontros com sensação de déjà-vu ou afinidade imediata. Relações aqui '
        'podem ajudar a encerrar pendências e integrar aprendizados antigos.'
    ),
}


def intensity_label(distance_km):
    """Classifica qualitativamente a proximidade de uma linha astrocartográfica."""
    if distance_km <= 250.0:
        return 'Influência intensa (até 250 km · ~2°)'
    if distance_km <= 500.0:
        return 'Influência média (250 a 500 km · ~4°)'
    if distance_km <= 750.0:
        return 'Influência fraca (500 a 750 km · ~6°)'
    if distance_km <= 1000.0:
        return 'Influência muito fraca (750 a 1000 km · ~8°)'
    return 'Fora da faixa de influência (> 1000 km)'


def describe_line(body, angle, distance_km, *, goal_id=None):
    """Retorna título, intensidade, perfil neutro e leitura astrológica para uma linha planetária."""
    body_label = BODY_LABELS.get(body, body)
    angle_label = ANGLE_LABELS.get(angle, angle)
    scenario_label = ANGLE_CLIENT_LABELS.get(angle, angle_label)
    scenario_short = ANGLE_CLIENT_SHORT.get(angle, angle_label)
    profile = profile_for_line(body, angle, goal_id=goal_id)
    summary = LINE_INTERPRETATIONS.get(
        (body, angle),
        f'Ativa temas ligados a {BODY_THEMES.get(body, body_label)} {ANGLE_THEMES.get(angle, angle_label)}.',
    )
    return {
        'title': f'{body_label} · {angle} ({angle_label})',
        'human_title': f'{body_label} · {scenario_short}',
        'scenario_label': scenario_label,
        'profile': profile['id'],
        'profile_label': profile['label'],
        'intensity': intensity_label(distance_km),
        'summary': summary,
    }


def describe_zenith(body, distance_km):
    """Retorna leitura astrológica para proximidade do ponto de Zênite de um astro."""
    body_label = BODY_LABELS.get(body, body)
    theme = BODY_THEMES.get(body, body_label)
    base = LINE_INTERPRETATIONS.get((body, 'MC'), '')
    return {
        'title': f'Zênite de {body_label}',
        'intensity': (
            'Pico de intensidade (Zênite direto)'
            if distance_km <= 200.0
            else 'Forte influência do Zênite'
        ),
        'summary': (
            f'Neste ponto, {body_label} estava diretamente acima da cabeça no momento do nascimento, '
            f'concentrando ao máximo a energia de {theme}. {base}'
        ).strip(),
    }


def describe_crossing(body_a, angle_a, body_b, angle_b):
    """Retorna leitura sintética para um cruzamento (paran) na mesma latitude."""
    label_a = BODY_LABELS.get(body_a, body_a)
    label_b = BODY_LABELS.get(body_b, body_b)
    theme_a = BODY_THEMES.get(body_a, label_a)
    theme_b = BODY_THEMES.get(body_b, label_b)
    return (
        f'Cruzamento na mesma latitude combinando {label_a} ({angle_a}) e {label_b} ({angle_b}): '
        f'entrelaça {theme_a} com {theme_b}, atuando como um pano de fundo contínuo nesta faixa do globo.'
    )


def describe_crossing_client(body_a, angle_a, body_b, angle_b):
    """Retorna rótulo e leitura em linguagem humana para um paran (visão do cliente)."""
    label_a = BODY_LABELS.get(body_a, body_a)
    label_b = BODY_LABELS.get(body_b, body_b)
    scenario_a = ANGLE_CLIENT_SHORT.get(angle_a, ANGLE_LABELS.get(angle_a, angle_a))
    scenario_b = ANGLE_CLIENT_SHORT.get(angle_b, ANGLE_LABELS.get(angle_b, angle_b))
    theme_a = BODY_THEMES.get(body_a, label_a)
    theme_b = BODY_THEMES.get(body_b, label_b)
    return {
        'body_a_label': label_a,
        'body_b_label': label_b,
        'scenario_a': scenario_a,
        'scenario_b': scenario_b,
        'human_label': f'{label_a} ({scenario_a}) + {label_b} ({scenario_b})',
        'human_summary': (
            f'Um tom de fundo que mistura {theme_a} com {theme_b}. '
            'Não é uma linha que você cruza: é um clima que acompanha toda essa altura do globo.'
        ),
    }
