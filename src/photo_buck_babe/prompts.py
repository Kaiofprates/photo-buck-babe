"""Prompts do Gemini (SDD, seção 8)."""

KNOWN_MILESTONES = [
    "primeiro sorriso",
    "primeira gargalhada",
    "segurou a cabeça",
    "rolou",
    "sentou",
    "engatinhou",
    "ficou em pé",
    "primeiros passos",
    "primeiro dente",
    "primeira papinha / comida sólida",
    "primeiro banho",
    "primeiro aniversário / mêsversário",
    "primeira viagem",
]

IMAGE_PROMPT = f"""Atue como um curador de fotografia e especialista em desenvolvimento infantil.
Analise esta foto de um bebê e responda EXATAMENTE com um JSON com estas chaves:
- "description": descrição visual objetiva em 1 frase (cenário, humor, elementos principais).
- "context": contexto percebido em poucas palavras (ex.: "passeio no parque", "hora do banho").
- "caption": legenda curta, doce e poética em português do Brasil, no máximo 100 caracteres.
- "milestone": se a foto mostra claramente um destes marcos, devolva-o exatamente como escrito
  na lista; caso contrário, null. Marcos: {"; ".join(KNOWN_MILESTONES)}.
- "quality": inteiro de 1 a 10 avaliando qualidade técnica e emocional (foco, luz, expressão).
- "estimated_age_months": idade aparente do bebê em meses (inteiro) ou null se não houver bebê.
Não inclua nada fora do JSON."""

SECTION_PROMPT = """Atue como um escritor afetuoso contando a história da família.
Escreva 1 a 2 parágrafos curtos (no máximo 4 linhas no total) em português do Brasil,
introduzindo a fase "{age_period}" da vida de {baby_name}.
Incorpore e celebre os seguintes destaques deste período: {highlights}.
O tom deve ser terno e voltado à construção de memórias duradouras.
Responda apenas com o texto, sem título nem aspas."""

GROUPING_PROMPT = """Você organiza um álbum de fotos de bebê. Abaixo há uma lista de fotos,
cada uma com id, data e descrição. Agrupe as fotos semelhantes em temas curtos em português
(ex.: "Dia no Parque", "Mêsversário"). Cada foto pode estar em no máximo um grupo; fotos
sem tema claro podem ficar de fora. Responda EXATAMENTE com um JSON:
{{"groups": [{{"title": "...", "image_ids": ["..."]}}]}}

Fotos:
{photos}"""
