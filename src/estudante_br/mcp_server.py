"""Servidor MCP SDK v2 (transporte stdio) 100% offline e zero-PII do estudante-br."""

from __future__ import annotations

import json

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from estudante_br import __version__
from estudante_br.acesso.fies_simulador import FiesSimulacaoInput, FiesSimulacaoResult
from estudante_br.acesso.fies_simulador import (
    simular_fies_financeiro as _simular_fies_financeiro,
)
from estudante_br.core.params import list_competencias, load_params
from estudante_br.core.snapshot import load_sisu_catalog
from estudante_br.direitos.aprendiz import AprendizInput, AprendizResult
from estudante_br.direitos.aprendiz import (
    calcular_direitos_aprendiz as _calcular_direitos_aprendiz,
)
from estudante_br.direitos.estagio import EstagioInput, EstagioResult
from estudante_br.direitos.estagio import (
    calcular_direitos_estagio as _calcular_direitos_estagio,
)
from estudante_br.direitos.meia_entrada import MeiaEntradaInput, MeiaEntradaResult
from estudante_br.direitos.meia_entrada import (
    consultar_meia_entrada_e_passe_livre as _consultar_meia_entrada_e_passe_livre,
)
from estudante_br.direitos.pnaes_bolsas import PnaesBolsasInput, PnaesBolsasResult
from estudante_br.direitos.pnaes_bolsas import (
    verificar_pnaes_e_acumulo_bolsas as _verificar_pnaes_e_acumulo_bolsas,
)
from estudante_br.sisu.cotas import CotasInput, CotasResult
from estudante_br.sisu.cotas import classificar_cotas_sisu as _classificar_cotas_sisu
from estudante_br.sisu.engine import SisuSimulacaoInput, SisuSimulacaoResult
from estudante_br.sisu.engine import simular_sisu_multi_enem as _simular_sisu_multi_enem

_READ_ONLY_ANNOTATIONS = ToolAnnotations(
    read_only_hint=True,
    destructive_hint=False,
    idempotent_hint=True,
    open_world_hint=False,
)


def create_mcp_server() -> MCPServer:
    """Cria e configura a instância do MCPServer com todas as 7 tools read-only e resources."""
    server = MCPServer(
        name="estudante-br",
        title="estudante-br (Direitos e Acesso Estudantil BR)",
        description=(
            "Motor determinístico, 100% offline e zero-PII para simulador SISU Multi-ENEM, "
            "Nova Lei de Cotas, FIES, PNAES/bolsas, estágio, jovem aprendiz e meia-entrada."
        ),
        instructions=(
            "Todas as ferramentas operam 100% offline sobre parâmetros TOML versionados e catálogo "
            "compacto do SISU embutido. Nunca envie CPF, NIS, número de inscrição do ENEM, RG, "
            "matrícula, nome completo ou e-mail — entradas com PII serão rejeitadas."
        ),
        website_url="https://vstiago.github.io/estudante-br/",
        version=__version__,
    )

    @server.tool(annotations=_READ_ONLY_ANNOTATIONS)
    def simular_sisu_multi_enem(entrada: SisuSimulacaoInput) -> SisuSimulacaoResult:
        """Simula SISU Multi-ENEM (melhor média entre 2024, 2025 e 2026 por oferta) offline."""
        return _simular_sisu_multi_enem(entrada)

    @server.tool(annotations=_READ_ONLY_ANNOTATIONS)
    def classificar_cotas_sisu(entrada: CotasInput) -> CotasResult:
        """Classifica modalidades da Lei de Cotas (Lei 14.723/2023), cascata e checklist."""
        return _classificar_cotas_sisu(entrada)

    @server.tool(annotations=_READ_ONLY_ANNOTATIONS)
    def simular_fies_financeiro(entrada: FiesSimulacaoInput) -> FiesSimulacaoResult:
        """Simula elegibilidade e projeção financeira no FIES, FIES Social e ProUni 50%."""
        return _simular_fies_financeiro(entrada)

    @server.tool(annotations=_READ_ONLY_ANNOTATIONS)
    def verificar_pnaes_e_acumulo_bolsas(entrada: PnaesBolsasInput) -> PnaesBolsasResult:
        """Analisa elegibilidade ao PNAES/PBP e matriz de compatibilidade de bolsas e vínculos."""
        return _verificar_pnaes_e_acumulo_bolsas(entrada)

    @server.tool(annotations=_READ_ONLY_ANNOTATIONS)
    def calcular_direitos_estagio(entrada: EstagioInput) -> EstagioResult:
        """Calcula limites de jornada, recesso remunerado e sinais de fraude no estágio."""
        return _calcular_direitos_estagio(entrada)

    @server.tool(annotations=_READ_ONLY_ANNOTATIONS)
    def calcular_direitos_aprendiz(entrada: AprendizInput) -> AprendizResult:
        """Calcula salário-hora mínimo, FGTS 2% e impactos BPC/Bolsa Família do aprendiz."""
        return _calcular_direitos_aprendiz(entrada)

    @server.tool(annotations=_READ_ONLY_ANNOTATIONS)
    def consultar_meia_entrada_e_passe_livre(entrada: MeiaEntradaInput) -> MeiaEntradaResult:
        """Consulta regras de Meia-Entrada (CIE/DNE), ID Jovem e Passe Livre estadual."""
        return _consultar_meia_entrada_e_passe_livre(entrada)

    @server.resource(
        "estudante-br://parametros/{competencia}",
        name="parametros_normativos",
        description="Parâmetros normativos versionados por competência (TOML serializado em JSON).",
        mime_type="application/json",
    )
    def read_parametros(competencia: str) -> str:
        params = load_params(competencia)
        return json.dumps(
            {
                "competencias_disponiveis": list_competencias(),
                "parametros": params.model_dump(mode="json"),
            },
            indent=2,
            ensure_ascii=False,
        )

    @server.resource(
        "estudante-br://catalogo-sisu/manifesto",
        name="catalogo_sisu_manifesto",
        description="Metadados, origem ativa e hash SHA-256 do catálogo SISU offline.",
        mime_type="application/json",
    )
    def read_catalogo_manifesto() -> str:
        _, manifest, origem = load_sisu_catalog()
        return json.dumps(
            {
                "origem": origem,
                "manifesto": manifest.model_dump(mode="json"),
            },
            indent=2,
            ensure_ascii=False,
        )

    return server


def run_stdio() -> None:
    """Inicia o servidor MCP no transporte stdio."""
    server = create_mcp_server()
    server.run(transport="stdio")


def run_stdio_cli() -> None:
    """Entrypoint console_scripts dedicado (`estudante-br-mcp`)."""
    run_stdio()


if __name__ == "__main__":
    run_stdio()
