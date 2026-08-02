# Software Design Document (SDD) - Photo Buck Bebê

## 1. Visão Geral do Projeto

O **Photo Buck Bebê** é um sistema automatizado em Python focado na criação de álbuns de fotos premium e afetivos para bebês. A ferramenta tem como objetivo facilitar a vida dos pais ao transformar pastas caóticas de fotos armazenadas no Google Drive em uma narrativa visual rica, organizada cronologicamente e aprimorada com inteligência artificial.

**Público-Alvo:** Pais recentes, familiares e fotógrafos que desejam compilar memórias dos primeiros anos de um bebê sem o esforço manual de curadoria, organização e diagramação.

**Proposta de Valor:**
- **Automação Completa:** Do download no Google Drive à geração do PDF.
- **Inteligência Artificial (Gemini):** Geração de legendas contextuais, textos afetivos, identificação de marcos de desenvolvimento e curadoria inteligente.
- **Design Profissional:** Layouts variados e estilizados em PDF, prontos para impressão ou compartilhamento digital.

## 2. Arquitetura do Sistema

O sistema é construído como uma aplicação de linha de comando (CLI) baseada em um pipeline de processamento em etapas sequenciais.

```mermaid
graph TD
    A[Google Drive] -->|Download Imagens| B(Drive Connector)
    B --> C(Metadata Extractor)
    C -->|Metadados EXIF| D(Timeline Builder)
    C -->|Imagens| E(Gemini Analyzer)
    E -->|Legendas & Marcos| D
    D -->|Modelo de Álbum| F(PDF Generator)
    F --> G[Álbum PDF Final]
    
    H[Configurações .env] --> B
    H --> E
```

### Fluxo de Dados

1. **Ingestão:** O `drive_connector` busca as imagens de um diretório específico do Google Drive.
2. **Extração:** O `metadata_extractor` lê a data de criação e localização (EXIF) de cada imagem.
3. **Análise de IA:** O `gemini_analyzer` processa imagens (ou um subconjunto amostral) via API para identificar o contexto, gerar legendas e destacar marcos importantes (ex: primeiro dente).
4. **Organização:** O `timeline_builder` correlaciona as imagens e os dados da IA, agrupando-as em blocos temporais (Recém-nascido, 1 Mês, etc.).
5. **Apresentação:** O `pdf_generator` transforma o modelo lógico do álbum em um documento visual usando templates.

## 3. Módulos do Sistema

### 3.1 `drive_connector`
Responsável pela autenticação e comunicação com a Google Drive API.
- **Funções Principais:** Listar arquivos em uma pasta, baixar arquivos (mantendo-os em memória ou cache local temporário).
- **Dependências:** `google-api-python-client`, `google-auth-oauthlib`, `google-auth-httplib2`.

### 3.2 `metadata_extractor`
Extrai dados brutos diretamente dos arquivos de imagem.
- **Funções Principais:** Ler tags EXIF, normalizar datas e coordenadas geográficas, calcular a idade do bebê baseada na data de nascimento fornecida.
- **Dependências:** `Pillow` (PIL), `piexif` ou `exifread`.

### 3.3 `gemini_analyzer`
Módulo de integração com a Google Gemini API (`google-genai>=1.0.0`).
- **Funções Principais:**
  - Analisar imagens enviando-as encodadas em base64 ou via upload.
  - Gerar descrições poéticas e curtas.
  - Avaliar a qualidade da foto (descarte de fotos borradas - curadoria básica).
- **Modelos:** `gemini-3-pro-image` (para visão) / `gemini-1.5-pro` (para consolidação de textos).

### 3.4 `timeline_builder`
O núcleo da lógica de negócios.
- **Funções Principais:**
  - Ordenar cronologicamente.
  - Criar "Seções" (ex: "O Primeiro Mês").
  - Selecionar as melhores fotos para "Herói" (página inteira) com base em métricas e insights do Gemini.

### 3.5 `pdf_generator`
Motor de renderização do documento.
- **Funções Principais:**
  - Carregar templates de páginas (Capa, Índice, Timeline, Colagens).
  - Embutir fontes customizadas (fontes cursivas/elegantes para bebê).
  - Renderizar o PDF.
- **Dependências:** `weasyprint` (preferível por usar HTML/CSS como template, facilitando o design) ou `reportlab`.

### 3.6 `cli`
Interface com o usuário.
- **Funções Principais:** Receber ID da pasta do Drive, nome do bebê, data de nascimento e pasta de saída.
- **Dependências:** `argparse` ou `click`.

## 4. Modelo de Dados

```python
from dataclasses import dataclass
from typing import List, Optional
from datetime import datetime

@dataclass
class ImageInfo:
    file_path: str
    drive_id: str
    date_taken: datetime
    location: Optional[str]
    width: int
    height: int
    
@dataclass
class AnalyzedImage(ImageInfo):
    caption: str
    milestone: Optional[str] # Ex: "Primeiro sorriso"
    quality_score: int # 1 a 10 (gerado por IA)

@dataclass
class PageLayout:
    layout_type: str # 'hero', 'split_2', 'grid_4', 'collage'
    images: List[AnalyzedImage]
    page_text: Optional[str]

@dataclass
class AlbumSection:
    title: str
    age_period: str # "1 Mês"
    intro_text: str # Texto gerado pelo Gemini
    pages: List[PageLayout]

@dataclass
class AlbumModel:
    baby_name: str
    birth_date: datetime
    sections: List[AlbumSection]
```

## 5. Contratos de API (Interfaces Internas)

- `drive_connector.download_folder(folder_id: str, dest_dir: str) -> List[str]`
- `metadata_extractor.extract_exif(file_path: str) -> ImageInfo`
- `gemini_analyzer.analyze_image(image_path_or_base64: str) -> dict` (retorna `{"caption": "...", "milestone": "...", "quality": 8}`)
- `gemini_analyzer.generate_section_intro(period: str, highlights: List[str]) -> str`
- `timeline_builder.build_album(baby_name: str, dob: datetime, images: List[AnalyzedImage]) -> AlbumModel`
- `pdf_generator.render(album: AlbumModel, output_path: str) -> bool`

## 6. Fluxo Principal

```mermaid
sequenceDiagram
    participant CLI
    participant Drive as Drive Connector
    participant Meta as Meta Extractor
    participant AI as Gemini Analyzer
    participant Builder as Timeline Builder
    participant PDF as PDF Generator

    CLI->>Drive: download_folder(folder_id)
    Drive-->>CLI: lista de arquivos locais
    loop Para cada arquivo
        CLI->>Meta: extract_exif(arquivo)
        Meta-->>CLI: ImageInfo
        CLI->>AI: analyze_image(base64/path)
        AI-->>CLI: legendas, marcos
    end
    CLI->>Builder: build_album(imagens_analisadas)
    Builder->>AI: generate_section_intro() para cada seção
    AI-->>Builder: textos poéticos
    Builder-->>CLI: AlbumModel
    CLI->>PDF: render(AlbumModel)
    PDF-->>CLI: Arquivo PDF gerado
```

## 7. Design do PDF / Layout

A ferramenta utilizará uma abordagem baseada em templates para garantir flexibilidade e beleza estética.

- **Capa:** 
  - Fundo em tom pastel suave (configurável).
  - Tipografia clássica e legível.
  - Foto "Hero" central (a de maior score quality do período recém-nascido).
  - Nome do bebê e data de nascimento.
- **Página de Abertura:** 
  - Pequena carta ou texto introdutório gerado pela IA descrevendo a jornada do nascimento até a data atual das fotos.
- **Separadores de Seção ("O 1º Mês", etc.):**
  - Fundo colorido com o texto poético gerado pelo Gemini (`generate_section_intro`).
- **Layouts de Fotos:**
  - `hero`: 1 foto ocupando a página toda com margem e legenda sutil no rodapé.
  - `split_2`: 2 fotos verticais lado a lado ou 2 horizontais empilhadas.
  - `grid_4`: 4 fotos em formato quadrado.
  - `collage`: Arranjo dinâmico de múltiplas fotos.
- **Contracapa:**
  - Estilizada com a data de geração do álbum e uma citação.
- **Tipografia e Cores:**
  - Sugestão: Fontes embutidas e cores suaves, com suporte a temas.

## 8. Integração com Gemini

A integração usará a nova biblioteca `google-genai>=1.0.0`, com a API key configurada via `.env`.

### Prompts Planejados

**1. Análise de Imagem (Visão)**
```text
Atue como um curador de fotografia e especialista em desenvolvimento infantil.
Analise esta foto de um bebê. Retorne EXATAMENTE um JSON com as seguintes chaves:
- "caption": Uma legenda curta, doce e descritiva (max 100 caracteres).
- "milestone": Se o bebê estiver alcançando um marco notável (primeiro sorriso, sentando, engatinhando, comendo sólidos), descreva em poucas palavras. Caso não haja um marco claro, retorne null.
- "quality": Uma nota inteira de 1 a 10 avaliando a qualidade técnica e emocional da foto (foco, iluminação, expressividade).
```

**2. Geração de Texto de Seção**
```text
Atue como um escritor afetuoso contando a história da família.
Escreva um pequeno parágrafo (max 4 linhas) introduzindo a fase "{age_period}" da vida do bebê {baby_name}. 
Incorpore e celebre os seguintes destaques deste período: {highlights_list}.
O tom deve ser terno e voltado para a construção de memórias duradouras.
```

## 9. Configuração e Variáveis de Ambiente

As configurações sensíveis e parâmetros de comportamento residirão no `.env`. A leitura não deve depender de bibliotecas externas complexas (podendo ser feita via `python-dotenv` ou parsing manual similar ao projeto de referência).

```env
GEMINI_API_KEY=AIzaSyA0JkqROARH6Of2nr7-luzjba7Ww1UBMSA
GOOGLE_DRIVE_CREDENTIALS_PATH=credentials.json # Opcional, dependendo da estratégia de auth
DEFAULT_THEME=pastel_blue
MAX_IMAGES_PER_ALBUM=100
```

## 10. Requisitos Não-Funcionais

- **Performance:** O processamento deve ser otimizado; chamadas pesadas de rede (Drive e Gemini) devem tratar timeouts e *rate limits*.
- **Limites de API:** O sistema deve implementar *exponential backoff* caso atinja limites de quota da API do Gemini (ex: 429 Too Many Requests).
- **Tamanho do PDF:** Imagens originais de alta resolução devem ser redimensionadas internamente antes da inclusão no PDF para garantir um arquivo final de tamanho razoável e performático para impressão.

## 11. Estratégia de Testes

- **Testes Unitários:** Foco em lógica pura, como cálculo de idade no `metadata_extractor` e funções de agrupamento no `timeline_builder`.
- **Mocks:** Mockar respostas do `google-genai` durante os testes para verificar os parsers de JSON e construção do modelo sem consumir quota de rede ou tokens.
- **Pipeline de Validação:** Testar a renderização do PDF final com dados estáticos para garantir que quebras de página e sobreposições não ocorram.

## 12. Riscos e Mitigações

| Risco | Impacto | Mitigação |
|---|---|---|
| Imagens sem metadados EXIF | Alto (compromete a timeline) | Usar data de modificação/criação do arquivo no Drive como *fallback*. |
| Resposta do Gemini fora do padrão JSON esperado | Médio | Usar funcionalidade de `response_schema` (Structured Outputs) se suportado pela SDK, ou implementar parse robusto usando regex para extrair o bloco JSON. |
| Rate limits do Gemini | Médio | Implementar política de retentativas (`retry`) com atrasos. |
| Complexidade e bugs de layout na geração do PDF | Médio | Iniciar com layouts muito simples e evoluir iterativamente, testando múltiplos cenários de resolução de fotos (retrato vs paisagem). |

---
*Documento SDD mantido como fonte única da verdade para a arquitetura do projeto Photo Buck Bebê.*
