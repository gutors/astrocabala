"""Textos interpretativos base de astrocartografia (linhas, zênites e parans)."""

from portal.astrocartography import ANGLE_LABELS, BODY_LABELS
from portal.astrocartography_methodology import (
    ANGLE_CLIENT_LABELS,
    ANGLE_CLIENT_SHORT,
    HORIZONS,
    profile_for_line,
)

HORIZON_PROFILE_GUIDANCE = {
    ('fluxo', 'viagem'): (
        'Para viagem curta: excelente sintonia — aproveite a fluidez, o descanso, o prazer e os '
        'encontros leves desta energia.'
    ),
    ('fluxo', 'temporada'): (
        'Para temporada: ritmo favorável para renovar o ânimo, criar conexões e viver uma fase '
        'mais aberta e inspiradora.'
    ),
    ('fluxo', 'moradia'): (
        'Para moradia: traz bem-estar e receptividade no dia a dia; vale equilibrar o conforto '
        'com objetivos práticos de longo prazo.'
    ),
    ('construcao', 'viagem'): (
        'Para viagem curta: energia produtiva e focada — ótima para viagens de negócios, estudos '
        'ou metas específicas, menos voltada ao descanso puro.'
    ),
    ('construcao', 'temporada'): (
        'Para temporada: excelente escolha para estruturar projetos, estudar, empreender ou '
        'consolidar resultados em meses a 2 anos.'
    ),
    ('construcao', 'moradia'): (
        'Para moradia: sustenta constância, carreira e crescimento concreto; pede organização '
        'para não transformar a rotina em cobrança excessiva.'
    ),
    ('transformacao', 'viagem'): (
        'Para viagem curta: experiência marcante e reveladora — boa para viradas de perspectiva, '
        'autoconhecimento ou retiros, em doses curtas.'
    ),
    ('transformacao', 'temporada'): (
        'Para temporada: potente para ciclos de reinvenção pessoal ou profissional com começo, '
        'meio e fim bem definidos.'
    ),
    ('transformacao', 'moradia'): (
        'Para moradia: energia profunda e intensa no longo prazo — pede clareza emocional e '
        'validação completa no Mapa Natal e no Mapa Relocado.'
    ),
}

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


def describe_line(body, angle, distance_km, *, goal_id=None, horizon=None):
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
    horizon_guidance = ''
    if horizon:
        resolved_horizon = horizon if horizon in HORIZONS else 'moradia'
        horizon_guidance = HORIZON_PROFILE_GUIDANCE.get(
            (profile['id'], resolved_horizon),
            '',
        )
    return {
        'title': f'{body_label} · {angle} ({angle_label})',
        'human_title': f'{body_label} · {scenario_short}',
        'scenario_label': scenario_label,
        'profile': profile['id'],
        'profile_label': profile['label'],
        'intensity': intensity_label(distance_km),
        'summary': summary,
        'horizon_guidance': horizon_guidance,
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


PARAN_PLACEMENT_PHRASES = {
    ('sun', 'MC'): (
        'o Sol no Meio do Céu coloca sua carreira, seu trabalho e sua imagem pública em evidência, '
        'trazendo protagonismo, liderança e vontade de ser reconhecido pelo que você constrói'
    ),
    ('sun', 'IC'): (
        'o Sol no Fundo do Céu leva calor, vitalidade e clareza para a vida doméstica, '
        'fortalecendo suas raízes, a família e o senso de propósito dentro de casa'
    ),
    ('sun', 'ASC'): (
        'o Sol no Ascendente acende sua vitalidade, confiança e presença pessoal, '
        'fazendo você se sentir mais autêntico, disposto e notado no dia a dia'
    ),
    ('sun', 'DSC'): (
        'o Sol no Descendente atrai parcerias luminosas, generosas e estimulantes, '
        'colocando pessoas fortes e expressivas no centro das suas relações'
    ),
    ('moon', 'MC'): (
        'a Lua no Meio do Céu aproxima a carreira, o trabalho e a exposição social da sua sensibilidade, '
        'do cuidado e da sintonia emocional com o público'
    ),
    ('moon', 'IC'): (
        'a Lua no Fundo do Céu desperta um forte sentimento de pertencimento, acolhimento e '
        'nutrição emocional no lar, na família e na vida íntima'
    ),
    ('moon', 'ASC'): (
        'a Lua no Ascendente deixa você mais intuitivo, receptivo e conectado aos próprios sentimentos, '
        'tornando sua presença mais empática e sensível ao ambiente'
    ),
    ('moon', 'DSC'): (
        'a Lua no Descendente favorece vínculos afetivos profundos, cuidado mútuo e relações '
        'que despertam intimidade e sensação de família'
    ),
    ('mercury', 'MC'): (
        'Mercúrio no Meio do Céu coloca sua voz, sua escrita e sua articulação de ideias em destaque '
        'na carreira, no trabalho e na forma como você se expõe socialmente'
    ),
    ('mercury', 'IC'): (
        'Mercúrio no Fundo do Céu traz movimento mental, estudos, leitura e conversas vivas '
        'para dentro de casa, das raízes e da rotina familiar'
    ),
    ('mercury', 'ASC'): (
        'Mercúrio no Ascendente ativa a curiosidade, a agilidade mental e a facilidade de comunicação, '
        'deixando você mais articulado, aberto a contatos e em constante aprendizado'
    ),
    ('mercury', 'DSC'): (
        'Mercúrio no Descendente aproxima pessoas comunicativas, curiosas e estimulantes, '
        'fazendo o diálogo e a troca intelectual guiarem suas parcerias'
    ),
    ('venus', 'MC'): (
        'Vênus no Meio do Céu traz charme, diplomacia, senso estético e boas alianças para a carreira, '
        'o trabalho e a imagem que você projeta socialmente'
    ),
    ('venus', 'IC'): (
        'Vênus no Fundo do Céu cria um clima de beleza, conforto, prazer e leveza dentro do lar, '
        'nas raízes e na convivência familiar'
    ),
    ('venus', 'ASC'): (
        'Vênus no Ascendente realça sua simpatia, magnetismo e prazer de viver, '
        'suavizando a forma como você chega nos ambientes e conquista as pessoas'
    ),
    ('venus', 'DSC'): (
        'Vênus no Descendente favorece romance, afinidade e parcerias harmoniosas, '
        'atraindo encontros prazerosos e relações equilibradas'
    ),
    ('mars', 'MC'): (
        'Marte no Meio do Céu acende a ambição, a coragem e a iniciativa direta na carreira, '
        'no trabalho e na visibilidade pública, pedindo liderança ativa e metas claras'
    ),
    ('mars', 'IC'): (
        'Marte no Fundo do Céu movimenta a vida doméstica e desperta vontade de agir, reformar, '
        'defender seu espaço e resolver pendências de família ou de raiz'
    ),
    ('mars', 'ASC'): (
        'Marte no Ascendente eleva sua energia física, assertividade e coragem para tomar decisões rápidas, '
        'deixando sua presença mais direta e independente'
    ),
    ('mars', 'DSC'): (
        'Marte no Descendente traz encontros intensos, apaixonados e desafiadores, '
        'em que as relações provocam movimento, entusiasmo e clareza de limites'
    ),
    ('jupiter', 'MC'): (
        'Júpiter no Meio do Céu abre horizontes de expansão, prestígio, estudos e oportunidades amplas '
        'na carreira, no trabalho e na projeção social'
    ),
    ('jupiter', 'IC'): (
        'Júpiter no Fundo do Céu traz expansão, criatividade, viagens e abertura para referências '
        'amplas ou estrangeiras dentro do lar, das raízes e da vida familiar'
    ),
    ('jupiter', 'ASC'): (
        'Júpiter no Ascendente amplia seu otimismo, confiança e abertura para novas experiências, '
        'passando uma presença generosa que tende a atrair boas portas abertas'
    ),
    ('jupiter', 'DSC'): (
        'Júpiter no Descendente favorece parcerias generosas, inspiradoras e expansivas, '
        'aproximando pessoas que ampliam sua visão de mundo e incentivam seu crescimento'
    ),
    ('saturn', 'MC'): (
        'Saturno no Meio do Céu pede seriedade, constância e responsabilidade na carreira, '
        'no trabalho e na imagem pública, construindo autoridade sólida passo a passo'
    ),
    ('saturn', 'IC'): (
        'Saturno no Fundo do Céu convida a estruturar bases firmes, cuidar da segurança material '
        'e amadurecer questões antigas ligadas ao lar e à família'
    ),
    ('saturn', 'ASC'): (
        'Saturno no Ascendente traz foco, sobriedade e senso de compromisso na sua postura pessoal, '
        'favorecendo projetos de longo prazo sem desperdiçar energia'
    ),
    ('saturn', 'DSC'): (
        'Saturno no Descendente pede vínculos maduros, leais e com combinados claros, '
        'testando a solidez das parcerias para que só o que é consistente permaneça'
    ),
    ('uranus', 'MC'): (
        'Urano no Meio do Céu quebra rotinas profissionais e abre espaço para caminhos autorais, '
        'inovação e independência na carreira e na forma como você aparece ao mundo'
    ),
    ('uranus', 'IC'): (
        'Urano no Fundo do Céu desperta necessidade de liberdade, frescor e um estilo menos convencional '
        'de viver o lar, a rotina privada e as próprias raízes'
    ),
    ('uranus', 'ASC'): (
        'Urano no Ascendente estimula autenticidade, reinvenção e sede de autonomia, '
        'encorajando você a se mostrar de um jeito mais livre e original'
    ),
    ('uranus', 'DSC'): (
        'Urano no Descendente atrai pessoas originais, independentes e estimulantes, '
        'trazendo novidades às relações e pedindo espaço e flexibilidade mútua'
    ),
    ('neptune', 'MC'): (
        'Netuno no Meio do Céu inspira uma vocação mais criativa, artística, terapêutica ou espiritual '
        'na carreira e na imagem pública, pedindo apenas cuidado com acordos pouco claros'
    ),
    ('neptune', 'IC'): (
        'Netuno no Fundo do Céu aprofunda a imaginação, o recolhimento e a sensibilidade dentro de casa, '
        'criando um lar mais poético, intuitivo e voltado à vida interior'
    ),
    ('neptune', 'ASC'): (
        'Netuno no Ascendente torna sua presença mais sensível, imaginativa e empática, '
        'excelente para criação e espiritualidade desde que você preserve seus limites'
    ),
    ('neptune', 'DSC'): (
        'Netuno no Descendente desperta encontros românticos, inspiradores e de forte sintonia sutil, '
        'convidando a unir entrega afetiva com pé no chão'
    ),
    ('pluto', 'MC'): (
        'Plutão no Meio do Céu intensifica a busca por propósito profundo e traz grandes viradas '
        'de poder, impacto e reinvenção na carreira e na visibilidade social'
    ),
    ('pluto', 'IC'): (
        'Plutão no Fundo do Céu mobiliza transformações profundas nas raízes, na vida íntima e na história '
        'familiar, abrindo espaço para cura e reconstrução emocional'
    ),
    ('pluto', 'ASC'): (
        'Plutão no Ascendente amplia seu magnetismo pessoal e sua força de vontade, '
        'provocando mudanças marcantes na maneira como você se posiciona diante da vida'
    ),
    ('pluto', 'DSC'): (
        'Plutão no Descendente atrai vínculos intensos e transformadores, '
        'que revelam verdades profundas e pedem transparência e equilíbrio nas relações'
    ),
    ('north_node', 'MC'): (
        'o Nodo Norte no Meio do Céu aponta uma direção de crescimento e propósito na carreira, '
        'no trabalho e no papel público que você veio desenvolver'
    ),
    ('north_node', 'IC'): (
        'o Nodo Norte no Fundo do Céu convida a construir novas raízes e um sentido de lar '
        'mais alinhado ao seu futuro, deixando para trás padrões antigos'
    ),
    ('north_node', 'ASC'): (
        'o Nodo Norte no Ascendente impulsiona você a assumir novas atitudes e expressar '
        'com mais autenticidade quem está se tornando'
    ),
    ('north_node', 'DSC'): (
        'o Nodo Norte no Descendente traz encontros significativos e parcerias '
        'que funcionam como catalisadores de novos ciclos na sua vida'
    ),
}

PARAN_ANGLE_BRIDGES = {
    ('ASC', 'MC'): (
        'Na prática, a forma como você se apresenta no dia a dia sustenta diretamente a sua projeção '
        'profissional e social — quem você é em cena impulsiona o que você realiza lá fora.'
    ),
    ('DSC', 'MC'): (
        'Na prática, carreira e relacionamentos andam de mãos dadas nesta faixa: parcerias, alianças '
        'e pessoas marcantes tendem a influenciar diretamente o seu trabalho e a sua visibilidade.'
    ),
    ('ASC', 'IC'): (
        'Na prática, o seu bem-estar íntimo e a forma como você se sente em casa se refletem direto '
        'na sua vitalidade, postura e presença diante do mundo.'
    ),
    ('DSC', 'IC'): (
        'Na prática, a vida íntima e o lar se entrelaçam com as suas relações — os encontros e parcerias '
        'desta faixa tendem a tocar fundo suas raízes e seu senso de pertencimento.'
    ),
    ('ASC', 'DSC'): (
        'Na prática, existe uma troca viva entre a sua identidade e os seus relacionamentos: '
        'aquilo que o outro espelha desperta diretamente a forma como você se expressa.'
    ),
    ('ASC', 'ASC'): (
        'Na prática, essas duas forças atuam juntas direto na sua identidade e na forma como você '
        'se coloca no mundo, deixando sua presença bem marcada.'
    ),
    ('DSC', 'DSC'): (
        'Na prática, essas duas energias se somam no campo das relações e parcerias, '
        'moldando o tipo de encontro e de vínculo que você tende a atrair aqui.'
    ),
    ('IC', 'MC'): (
        'Na prática, o eixo entre vida íntima e carreira fica especialmente ativo, '
        'pedindo equilíbrio entre a base emocional em casa e a exposição pública.'
    ),
}


def _paran_placement_phrase(body, angle):
    phrase = PARAN_PLACEMENT_PHRASES.get((body, angle))
    if phrase:
        return phrase
    label = BODY_LABELS.get(body, body)
    theme = BODY_THEMES.get(body, label)
    angle_theme = ANGLE_THEMES.get(angle, ANGLE_LABELS.get(angle, angle))
    return f'{label} ativa {theme} {angle_theme}'


def _paran_bridge(angle_a, angle_b):
    pair = tuple(sorted((angle_a, angle_b)))
    return PARAN_ANGLE_BRIDGES.get(
        pair,
        'Na prática, essas duas áreas da vida conversam o tempo todo como um clima contínuo nesta faixa do globo.',
    )


def describe_crossing(body_a, angle_a, body_b, angle_b):
    """Retorna leitura astrológica integrada para um cruzamento (paran) na mesma latitude."""
    phrase_a = _paran_placement_phrase(body_a, angle_a)
    phrase_b = _paran_placement_phrase(body_b, angle_b)
    bridge = _paran_bridge(angle_a, angle_b)
    return (
        f'Nesta faixa de latitude, {phrase_a}, enquanto {phrase_b}. '
        f'{bridge}'
    )


def describe_crossing_client(body_a, angle_a, body_b, angle_b):
    """Retorna rótulo e leitura em linguagem humana para um paran (visão do cliente)."""
    label_a = BODY_LABELS.get(body_a, body_a)
    label_b = BODY_LABELS.get(body_b, body_b)
    scenario_a = ANGLE_CLIENT_SHORT.get(angle_a, ANGLE_LABELS.get(angle_a, angle_a))
    scenario_b = ANGLE_CLIENT_SHORT.get(angle_b, ANGLE_LABELS.get(angle_b, angle_b))
    return {
        'body_a_label': label_a,
        'body_b_label': label_b,
        'scenario_a': scenario_a,
        'scenario_b': scenario_b,
        'human_label': f'{label_a} ({scenario_a}) + {label_b} ({scenario_b})',
        'human_summary': describe_crossing(body_a, angle_a, body_b, angle_b),
    }
