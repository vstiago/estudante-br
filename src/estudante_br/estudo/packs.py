"""Especificação v1.0, validador LDA/SHA-256 e pacote demo MIT (.estudante-pack.json.gz)."""

from __future__ import annotations

import gzip
import hashlib
import io
import json
import re
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from estudante_br.core.zero_pii import StrictZeroPIIModel, validate_no_pii_text

PACK_SCHEMA_VERSION: Literal["1.0"] = "1.0"

ExamType = Literal["enem", "encceja_fund", "encceja_medio", "etec", "if_tecnico", "calibracao_mit"]
QuestionKind = Literal["objetiva", "discursiva_rubrica"]
AllowedLicense = Literal["MIT", "Apache-2.0", "CC-BY-4.0", "CC0-1.0", "Public-Domain-BR"]

BLOCKED_SOURCE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "yunger7/enem-api / enem.dev (GPL-2.0 incompatível com núcleo MIT)",
        re.compile(r"yunger7|enem-api|enem\.dev", re.I),
    ),
    (
        "BLUEX v1 sem licença explícita",
        re.compile(r"\bbluex[\s_-]?v?1\b|portuguese-benchmark-datasets/bluex(?!v2)", re.I),
    ),
    (
        "Licença GPL/AGPL incompatível",
        re.compile(
            r"\b(?:a?gpl(?:-[23](?:\.0)?)?|all[\s_-]+rights[\s_-]+reserved)\b",
            re.I,
        ),
    ),
)

_BROKEN_VISUAL_RE = re.compile(
    r"\[(?:imagem|figura|grafico|gráfico|tabela)\s*(?:ausente|nao\s*disponivel|não\s*disponível)?\]|"
    r"\b(?:imagem\s+ausente|figura\s+ausente|missing\s+image)\b",
    re.I,
)


class PackQuestion(StrictZeroPIIModel):
    """Questão estruturada Zero-PII dentro de um `.estudante-pack.json.gz`."""

    id: str = Field(min_length=3, max_length=96, pattern=r"^[a-zA-Z0-9._-]+$")
    exam_type: ExamType
    year: int = Field(ge=1998, le=2035)
    area: str = Field(min_length=2, max_length=64)
    discipline: str = Field(min_length=2, max_length=80)
    topic: str = Field(min_length=2, max_length=120)
    question_kind: QuestionKind = "objetiva"
    stem: str = Field(min_length=15, max_length=6000)
    has_image_dependency: bool = False
    alt_text: str | None = Field(default=None, max_length=3000)
    alternatives: dict[str, str] = Field(default_factory=dict)
    correct_option: str | None = Field(default=None, max_length=8)
    rubric_criteria: list[str] = Field(default_factory=list)
    explanation: str = Field(min_length=10, max_length=4000)
    official_caderno_url: str | None = Field(default=None, max_length=400)
    copyright_notice: str = Field(min_length=6, max_length=300)
    source_license: AllowedLicense
    source_reference: str = Field(min_length=4, max_length=300)
    contains_third_party_copyright: bool = False

    @model_validator(mode="after")
    def _validate_question_contract(self) -> PackQuestion:
        combined_prov = f"{self.copyright_notice} {self.source_reference} {self.source_license}"
        for reason, pat in BLOCKED_SOURCE_PATTERNS:
            if pat.search(combined_prov):
                raise ValueError(f"Fonte/licença bloqueada pela auditoria LDA: {reason}")

        if _BROKEN_VISUAL_RE.search(self.stem):
            raise ValueError(
                f"Questão '{self.id}' contém placeholder visual quebrado sem audiodescrição limpa."
            )

        if self.has_image_dependency:
            alt = (self.alt_text or "").strip()
            if len(alt) < 20:
                raise ValueError(
                    f"Questão '{self.id}' declara dependência visual e exige alt_text >= 20 "
                    "caracteres (requisito WCAG de acessibilidade)."
                )

        if self.question_kind == "objetiva":
            if len(self.alternatives) < 4:
                raise ValueError(
                    f"Questão objetiva '{self.id}' deve possuir ao menos 4 alternativas."
                )
            if not self.correct_option or self.correct_option not in self.alternatives:
                raise ValueError(
                    f"Questão objetiva '{self.id}' exige correct_option presente em alternatives."
                )
        elif not self.rubric_criteria:
            raise ValueError(f"Questão discursiva '{self.id}' exige rubric_criteria preenchido.")

        for field_val in (self.stem, self.explanation, self.alt_text or ""):
            validate_no_pii_text(field_val, field_name=f"question:{self.id}")

        return self


class EstudantePack(StrictZeroPIIModel):
    """Contrato completo do arquivo `.estudante-pack.json.gz`."""

    schema_version: Literal["1.0"] = "1.0"
    pack_id: str = Field(min_length=3, max_length=80, pattern=r"^[a-z0-9][a-z0-9._-]+$")
    title: str = Field(min_length=5, max_length=160)
    description: str = Field(min_length=10, max_length=500)
    exam_type: ExamType
    source_license: AllowedLicense
    copyright_notice: str = Field(min_length=6, max_length=300)
    source_reference: str = Field(min_length=4, max_length=300)
    contains_third_party_copyright: bool = False
    is_core_bundle_safe: bool = False
    created_at: str = Field(min_length=10, max_length=40)
    questions: list[PackQuestion] = Field(min_length=1, max_length=10000)

    @model_validator(mode="after")
    def _validate_pack_integrity(self) -> EstudantePack:
        prov = f"{self.copyright_notice} {self.source_reference} {self.source_license}"
        for reason, pat in BLOCKED_SOURCE_PATTERNS:
            if pat.search(prov):
                raise ValueError(f"Pacote rejeitado pela auditoria LDA: {reason}")

        seen_ids: set[str] = set()
        for q in self.questions:
            if q.id in seen_ids:
                raise ValueError(f"ID de questão duplicado no pacote: '{q.id}'")
            seen_ids.add(q.id)
            if self.is_core_bundle_safe and q.contains_third_party_copyright:
                raise ValueError(
                    f"Questão '{q.id}' possui contains_third_party_copyright=True, incompatível "
                    "com is_core_bundle_safe=True."
                )

        if self.is_core_bundle_safe and self.contains_third_party_copyright:
            raise ValueError("Pacote core-safe não pode declarar contains_third_party_copyright.")

        return self


class EstudantePackManifest(BaseModel):
    """Manifesto JSON complementar para validação de integridade SHA-256."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal["1.0"] = "1.0"
    pack_id: str
    title: str
    exam_type: ExamType
    source_license: AllowedLicense
    copyright_notice: str
    contains_third_party_copyright: bool
    is_core_bundle_safe: bool
    total_questions: int
    sha256_gzip: str
    sha256_json: str
    size_bytes: int


class PackValidationResult(BaseModel):
    """Resultado determinístico de validação de pacote `.estudante-pack.json.gz`."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    valido: bool
    pack_id: str | None = None
    title: str | None = None
    exam_type: str | None = None
    source_license: str | None = None
    total_questions: int = 0
    sha256_gzip: str
    sha256_json: str | None = None
    size_bytes: int
    contains_third_party_copyright: bool = False
    is_core_bundle_safe: bool = False
    wcag_alt_text_ok: bool = True
    erros: list[str] = Field(default_factory=list)


def sha256_hex(raw: bytes) -> str:
    """Retorna hash SHA-256 em hexadecimal minúsculo."""
    return hashlib.sha256(raw).hexdigest()


def serialize_pack_gz(pack: EstudantePack) -> tuple[bytes, EstudantePackManifest]:
    """Serializa `EstudantePack` em gzip determinístico (`mtime=0`) e gera manifesto SHA-256."""
    json_bytes = (
        json.dumps(
            pack.model_dump(mode="json"),
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode("utf-8")

    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", compresslevel=9, mtime=0) as gz:
        gz.write(json_bytes)
    gz_bytes = buf.getvalue()

    manifest = EstudantePackManifest(
        schema_version=PACK_SCHEMA_VERSION,
        pack_id=pack.pack_id,
        title=pack.title,
        exam_type=pack.exam_type,
        source_license=pack.source_license,
        copyright_notice=pack.copyright_notice,
        contains_third_party_copyright=pack.contains_third_party_copyright,
        is_core_bundle_safe=pack.is_core_bundle_safe,
        total_questions=len(pack.questions),
        sha256_gzip=sha256_hex(gz_bytes),
        sha256_json=sha256_hex(json_bytes),
        size_bytes=len(gz_bytes),
    )
    return gz_bytes, manifest


def decode_pack_bytes(raw_bytes: bytes) -> tuple[EstudantePack, str, str]:
    """Decodifica bytes `.estudante-pack.json.gz` (ou JSON puro) e valida o schema estrito."""
    gz_sha = sha256_hex(raw_bytes)
    json_bytes = gzip.decompress(raw_bytes) if raw_bytes[:2] == b"\x1f\x8b" else raw_bytes
    json_sha = sha256_hex(json_bytes)
    payload = json.loads(json_bytes.decode("utf-8"))
    pack = EstudantePack.model_validate(payload)
    return pack, gz_sha, json_sha


def validate_pack_bytes(
    raw_bytes: bytes,
    *,
    expected_sha256: str | None = None,
    require_core_safe: bool = False,
) -> PackValidationResult:
    """Valida bytes de `.estudante-pack.json.gz` com verificação opcional de SHA-256 e LDA."""
    gz_sha = sha256_hex(raw_bytes)
    errors: list[str] = []

    if expected_sha256 and gz_sha != expected_sha256.strip().lower():
        errors.append(
            f"SHA-256 divergente: esperado {expected_sha256.strip().lower()}, obtido {gz_sha}."
        )

    try:
        pack, _, json_sha = decode_pack_bytes(raw_bytes)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValidationError, ValueError) as exc:
        errors.append(str(exc))
        return PackValidationResult(
            valido=False,
            sha256_gzip=gz_sha,
            size_bytes=len(raw_bytes),
            wcag_alt_text_ok=False,
            erros=errors,
        )

    if require_core_safe and (not pack.is_core_bundle_safe or pack.contains_third_party_copyright):
        errors.append(
            "Pacote não cumpre o critério is_core_bundle_safe=True / zero direitos de terceiros."
        )

    wcag_ok = all(
        (not q.has_image_dependency) or len((q.alt_text or "").strip()) >= 20
        for q in pack.questions
    )

    return PackValidationResult(
        valido=len(errors) == 0,
        pack_id=pack.pack_id,
        title=pack.title,
        exam_type=pack.exam_type,
        source_license=pack.source_license,
        total_questions=len(pack.questions),
        sha256_gzip=gz_sha,
        sha256_json=json_sha,
        size_bytes=len(raw_bytes),
        contains_third_party_copyright=pack.contains_third_party_copyright,
        is_core_bundle_safe=pack.is_core_bundle_safe,
        wcag_alt_text_ok=wcag_ok,
        erros=errors,
    )


def validate_pack_file(
    path: Path,
    *,
    expected_sha256: str | None = None,
    require_core_safe: bool = False,
) -> PackValidationResult:
    """Lê e valida um arquivo `.estudante-pack.json.gz` local."""
    raw_bytes = path.read_bytes()
    return validate_pack_bytes(
        raw_bytes,
        expected_sha256=expected_sha256,
        require_core_safe=require_core_safe,
    )


def build_demo_calibration_pack() -> EstudantePack:
    """Constrói pacote de calibração 100% original (MIT, 12 questões, zero terceiros)."""
    copyright_note = (
        "Obra original e autoral de calibração do projeto estudante-br (licença MIT, zero "
        "material de terceiros)."
    )
    ref = "estudante-br://estudo/demo-mit-v1"

    def _q(
        qid: str,
        area: str,
        discipline: str,
        topic: str,
        stem: str,
        alternatives: dict[str, str],
        correct: str,
        explanation: str,
        *,
        has_img: bool = False,
        alt_text: str | None = None,
    ) -> PackQuestion:
        return PackQuestion(
            id=qid,
            exam_type="calibracao_mit",
            year=2027,
            area=area,
            discipline=discipline,
            topic=topic,
            question_kind="objetiva",
            stem=stem,
            has_image_dependency=has_img,
            alt_text=alt_text,
            alternatives=alternatives,
            correct_option=correct,
            explanation=explanation,
            copyright_notice=copyright_note,
            source_license="MIT",
            source_reference=ref,
            contains_third_party_copyright=False,
        )

    questions = [
        _q(
            "demo-mat-01",
            "Matemática",
            "Matemática e suas Tecnologias",
            "Escalas e Razão",
            (
                "Em uma maquete escolar construída na escala 1:250, uma quadra retangular "
                "mede 16 cm de comprimento por 8 cm de largura. Qual é a área real dessa quadra, "
                "em metros quadrados?"
            ),
            {"A": "320 m2", "B": "400 m2", "C": "800 m2", "D": "1.600 m2", "E": "3.200 m2"},
            "C",
            "Na escala 1:250, 16 cm correspondem a 40 m e 8 cm a 20 m; logo 40 x 20 = 800 m2.",
        ),
        _q(
            "demo-mat-02",
            "Matemática",
            "Matemática e suas Tecnologias",
            "Média Ponderada SISU",
            (
                "Um curso adota pesos 2 (Linguagens), 1 (Humanas), 2 (Natureza), 3 (Matemática) "
                "e 2 (Redação). Se um candidato eleva sua Redação em 120 pontos mantendo todas as "
                "demais notas constantes, quanto sua média ponderada no SISU aumenta?"
            ),
            {
                "A": "12,0 pontos",
                "B": "24,0 pontos",
                "C": "30,0 pontos",
                "D": "60,0 pontos",
                "E": "120,0 pontos",
            },
            "B",
            "Soma dos pesos = 10. Ganho na média = (120 x 2) / 10 = 24,0 pontos.",
        ),
        _q(
            "demo-mat-03",
            "Matemática",
            "Matemática e suas Tecnologias",
            "Probabilidade Simples",
            (
                "Um estudante separa 15 flashcards de Biologia (6 de Genética, 5 de Ecologia e "
                "4 de Citologia) e sorteia 1 carta ao acaso sem olhar. Qual é a probabilidade "
                "de a carta sorteada ser de Genética ou Citologia?"
            ),
            {"A": "2/5", "B": "1/3", "C": "2/3", "D": "3/5", "E": "11/15"},
            "C",
            "Eventos disjuntos: (6 + 4) / 15 = 10/15 = 2/3.",
        ),
        _q(
            "demo-nat-01",
            "Ciências da Natureza",
            "Física",
            "Energia Elétrica e kWh",
            (
                "Uma luminária LED de 15 W permanece acesa durante 4 horas por noite ao longo de "
                "30 dias de estudo. Qual foi o consumo elétrico mensal desse equipamento em kWh?"
            ),
            {"A": "0,18 kWh", "B": "1,80 kWh", "C": "18,0 kWh", "D": "0,60 kWh", "E": "6,00 kWh"},
            "B",
            "Potência = 0,015 kW; tempo total = 4 x 30 = 120 h; energia = 0,015 x 120 = 1,80 kWh.",
        ),
        _q(
            "demo-nat-02",
            "Ciências da Natureza",
            "Química",
            "Estequiometria e Concentração",
            (
                "Um técnico prepara 500 mL de solução aquosa dissolvendo 20 g de soluto com massa "
                "molar igual a 40 g/mol. Qual é a concentração em quantidade de matéria (mol/L)?"
            ),
            {
                "A": "0,25 mol/L",
                "B": "0,50 mol/L",
                "C": "1,00 mol/L",
                "D": "2,00 mol/L",
                "E": "4,00 mol/L",
            },
            "C",
            "n = 20 / 40 = 0,5 mol em 0,5 L -> M = 0,5 / 0,5 = 1,00 mol/L.",
        ),
        _q(
            "demo-nat-03",
            "Ciências da Natureza",
            "Biologia",
            "Ecologia e Fluxo de Energia",
            (
                "Considerando uma cadeia alimentar linear composta por algas -> microcrustáceos "
                "-> lambaris -> garças, e uma transferência média de 10% da energia entre níveis "
                "tróficos, o que acontece com a energia disponível nas garças?"
            ),
            {
                "A": "É maior que nos microcrustáceos devido ao acúmulo metabólico.",
                "B": "Corresponde a aproximadamente 0,1% da energia assimilada pelas algas.",
                "C": "Permanece constante em todos os quatro níveis tróficos.",
                "D": "Retorna integralmente às algas sem perdas térmicas na respiração.",
                "E": "É 100 vezes maior que a energia fixada na fotossíntese.",
            },
            "B",
            "100% -> 10% -> 1% -> 0,1% no quarto nível trófico (consumidores terciários).",
        ),
        _q(
            "demo-hum-01",
            "Ciências Humanas",
            "História / Sociologia",
            "Constituição de 1988 e Educação",
            (
                "O artigo 205 da Constituição Federal de 1988 estabelece a educação como direito "
                "de todos e dever do Estado e da família. Esse princípio relaciona a cidadania "
                "democrática diretamente à:"
            ),
            {
                "A": "restrição do ensino público apenas a quem comprove vínculo formal CLT.",
                "B": "universalização do acesso educacional para pleno exercício da cidadania.",
                "C": "substituição integral das redes municipais pela iniciativa privada.",
                "D": "suspensão da gratuidade em instituições públicas de ensino superior.",
                "E": "cobrança de matrícula compulsória para manutenção de bibliotecas escolares.",
            },
            "B",
            "O art. 205 da CF/1988 vincula educação ao desenvolvimento da pessoa e da cidadania.",
        ),
        _q(
            "demo-hum-02",
            "Ciências Humanas",
            "Geografia",
            "Urbanização e Mobilidade",
            (
                "O crescimento periférico desconectado dos polos de emprego amplia os tempos de "
                "deslocamento pendular em regiões metropolitanas. Sob ótica urbana e social, "
                "políticas de passe livre estudantil tendem a:"
            ),
            {
                "A": "elevar a evasão escolar ao limitar o acesso a bibliotecas.",
                "B": "reduzir barreiras econômicas de permanência para estudantes de baixa renda.",
                "C": "eliminar a necessidade de planejamento de transporte coletivo urbano.",
                "D": "restringir a circulação apenas a veículos individuais motorizados.",
                "E": "impedir a integração entre ensino médio e educação profissional.",
            },
            "B",
            "O custo do transporte é fator clássico de evasão; subsídios ampliam permanência.",
        ),
        _q(
            "demo-lin-01",
            "Linguagens e Redação",
            "Redação ENEM — Competência 5",
            "Proposta de Intervenção",
            (
                "Na Grade Específica do ENEM, um parágrafo de conclusão traz: 'O Ministério da "
                "Educação (Agente) deve ampliar oficinas de leitura (Ação) nas escolas públicas "
                "por meio de editais de fomento (Meio/Modo), a fim de reduzir a evasão escolar "
                "(Efeito)'. O que falta para alcançar 200 pontos na Competência 5?"
            ),
            {
                "A": "Título centralizado na linha 1.",
                "B": "Assinatura ao final da folha de redação.",
                "C": "Detalhamento de ao menos um dos quatro elementos apresentados.",
                "D": "Citação literal do texto motivador da prova.",
                "E": "Substituição da conclusão por um poema narrativo.",
            },
            "C",
            (
                "A C5 pontua 40 pts por elemento válido: Agente, Ação, Meio/Modo, "
                "Efeito e Detalhamento."
            ),
        ),
        _q(
            "demo-lin-02",
            "Linguagens e Redação",
            "Língua Portuguesa",
            "Coesão Textual (C4)",
            (
                "Ao iniciar o terceiro parágrafo após um argumento de causa histórica, qual "
                "operador argumentativo estabelece adição de novo argumento mantendo a norma "
                "padrão dissertativa?"
            ),
            {
                "A": "Ademais,",
                "B": "Portanto,",
                "C": "Tipo assim,",
                "D": "Entretanto,",
                "E": "Em suma,",
            },
            "A",
            (
                "'Ademais' introduz progressão argumentativa por adição de argumento; "
                "'Portanto' conclui."
            ),
        ),
        _q(
            "demo-dir-01",
            "Educação & Cidadania",
            "Acesso ao Ensino Superior",
            "Nova Lei de Cotas (14.723/2023)",
            (
                "Pela Lei nº 14.723/2023, se uma candidata de escola pública, baixa renda (<= 1 SM "
                "per capita) e autodeclarada parda obtiver nota suficiente para aprovação na "
                "Ampla Concorrência (AC), como a vaga é alocada no SISU?"
            ),
            {
                "A": "Ocupa primeiro a cota LB_PPI obrigatoriamente.",
                "B": "É aprovada na Ampla Concorrência, liberando a vaga reservada da cota.",
                "C": "Perde o direito de participar da chamada regular.",
                "D": "É transferida automaticamente para o FIES sem vaga pública.",
                "E": "Concorre apenas na cota LI_EP sem análise de AC.",
            },
            "B",
            "Pela Lei 14.723/2023, todos concorrem primeiro em AC e só descem às cotas em cascata.",
        ),
        _q(
            "demo-dir-02",
            "Educação & Cidadania",
            "Direitos do Estudante",
            "Lei do Estágio e Frequência",
            (
                "Observe o diagrama textual acessível abaixo sobre permanência estudantil no "
                "Ensino Médio público e responda qual patamar garante o benefício mensal do "
                "Pé-de-Meia sem alerta de perda:"
            ),
            {
                "A": "Frequência entre 75% e 79,9% já garante o incentivo mensal.",
                "B": "Frequência mínima de 80% evita a suspensão do incentivo de frequência.",
                "C": "Frequência de 60% é aceita para Ensino Médio regular.",
                "D": "Estagiários perdem automaticamente a aprovação escolar mesmo com 90%.",
                "E": "Não há qualquer relação entre faltas e programas de permanência.",
            },
            "B",
            "LDB aprova com 75% (60% pré-escola), mas o Pé-de-Meia exige >= 80% de frequência.",
            has_img=True,
            alt_text=(
                "Escala horizontal comparando 3 faixas: 60% mínimo na pré-escola, 75% piso de "
                "aprovação da LDB (zona crítica até 79,9%) e 80% piso mensal do Pé-de-Meia."
            ),
        ),
    ]

    return EstudantePack(
        schema_version="1.0",
        pack_id="demo-calibracao-mit-v1",
        title="Pacote de Calibração Zero-Copyright (MIT — 12 Questões)",
        description=(
            "Pacote demonstrativo 100% autoral sob licença MIT para testar Simulado, Caderno "
            "de Erros e Revisão Espaçada SM-2 totalmente offline sem direitos de terceiros."
        ),
        exam_type="calibracao_mit",
        source_license="MIT",
        copyright_notice=copyright_note,
        source_reference=ref,
        contains_third_party_copyright=False,
        is_core_bundle_safe=True,
        created_at="2026-12-15",
        questions=questions,
    )


__all__ = [
    "BLOCKED_SOURCE_PATTERNS",
    "PACK_SCHEMA_VERSION",
    "AllowedLicense",
    "EstudantePack",
    "EstudantePackManifest",
    "ExamType",
    "PackQuestion",
    "PackValidationResult",
    "QuestionKind",
    "build_demo_calibration_pack",
    "decode_pack_bytes",
    "serialize_pack_gz",
    "sha256_hex",
    "validate_pack_bytes",
    "validate_pack_file",
]
