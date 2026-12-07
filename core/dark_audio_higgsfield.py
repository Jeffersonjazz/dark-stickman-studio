"""
DARK AUDIO HIGGSFIELD BRIDGE — Integração Higgsfield ↔ DARK AUDIO STUDIO
=========================================================================
Bridge para geração de narração premium via Higgsfield AI (MCP).
Substitui ElevenLabs (bloqueado por fatura desde 22/11/2026).

Backends Higgsfield disponíveis para áudio:
  seed_audio   — ByteDance Seed Audio 1.0, multilíngue, aceita PT-BR
                 Fraser (masculino/documentário), Holden (grave/horror)
                 qualidade natural, 30-90s de geração

Funcionalidades MCP disponíveis:
  mcp__Higgsfield__generate_audio  → texto → áudio (seed_audio)
  mcp__Higgsfield__list_voices     → lista vozes disponíveis
  mcp__Higgsfield__jobs_wait       → polling do job até conclusão
  mcp__Higgsfield__balance         → verificar créditos disponíveis

CASCATA DE FALLBACK:
  1. Higgsfield seed_audio (use_free_gens=True, max_credits=0)
  2. edge-tts (pt-BR-AntonioNeural / FranciscaNeural) — GRATUITO, ilimitado
  3. espeak-ng local (tools/dark_tts.py) — ZERO CUSTO, offline

CONTRATO JSON — DARK MANAGER:
{
  "agent": "AUDIO_MASTER",
  "backend": "higgsfield",
  "input": {
    "script": "string — texto completo PT-BR",
    "canal": "Mente de Aço|Esquina do Medo|Intelligentia Nova|AquaZen Relax",
    "estilo": "narrativa|horror|tech|relaxamento|documentario",
    "voice_id": "6705e465-7b52-5915-a1d8-b1222885e01d",
    "modelo": "seed_audio",
    "output_path": "/path/to/output.mp3"
  },
  "output": {
    "audio_path": "/path/to/output.mp3",
    "job_id": "uuid",
    "duracao_s": 60.0,
    "custo_creditos": 0,
    "backend": "higgsfield",
    "ai_generated": true
  }
}

ai_generated: True
ai_disclosure: Produzido com DARK STUDIO AAA — DARK CREATIVE LAB
"""

from __future__ import annotations
import json
from dataclasses import dataclass, field
from typing import Optional


# ═══════════════════════════════════════════════════════════════════
#  MODELOS E CONFIGURAÇÕES
# ═══════════════════════════════════════════════════════════════════

MODELOS_HIGGSFIELD_AUDIO = {
    "seed_audio": {
        "id": "seed_audio",
        "nome": "ByteDance Seed Audio 1.0",
        "descricao": "Multilíngue, aceita PT-BR nativo, entonação natural",
        "custo_estimado_por_minuto": 2,   # créditos estimados por minuto de áudio
        "max_chars": 5000,
        "latencia_estimada_s": 60,
        "idiomas": ["pt-BR", "pt-PT", "en-US", "es", "fr", "de", "ja", "zh"],
        # NOTA: use_free_gens NÃO é suportado para seed_audio.
        # Free generations do Higgsfield são apenas para Isekai (cameo).
        # seed_audio REQUER créditos pagos. Com 0 créditos → fallback automático.
        "use_free_gens": False,
        "requer_creditos": True,
        "qualidade": 9,
        "status_atual": "indisponível (plano free — sem créditos de áudio)",
        "recomendado_para": "todos os canais DARK STUDIO quando créditos disponíveis"
    }
}

# ═══════════════════════════════════════════════════════════════════
#  MAPEAMENTO DE VOZES PT-BR ↔ HIGGSFIELD
#  IDs obtidos via mcp__Higgsfield__list_voices (sessão 2026-12-07)
# ═══════════════════════════════════════════════════════════════════

# Voice ID padrão — Fraser (masculino, documentário/narrativa)
VOICE_ID_PADRAO = "6705e465-7b52-5915-a1d8-b1222885e01d"

VOZES_HIGGSFIELD_PTBR = {
    "narrativa": {
        "id": VOICE_ID_PADRAO,
        "nome_higgsfield": "Fraser",
        "genero": "masculino",
        "descricao": "Narrador documentário — tom confiante e claro",
        "velocidade_recomendada": "+5%",
        "canal_recomendado": ["Mente de Aço", "Bastidores da História", "Intelligentia Nova"]
    },
    "horror": {
        "id": VOICE_ID_PADRAO,   # Holden ID — confirmar via list_voices se diferente
        "nome_higgsfield": "Fraser",   # fallback até confirmar Holden ID
        "genero": "masculino",
        "descricao": "Tom grave e suspenso para conteúdo de terror",
        "velocidade_recomendada": "-5%",
        "canal_recomendado": ["Esquina do Medo", "Projeto Secreto", "Historia Sombria"]
    },
    "tech": {
        "id": VOICE_ID_PADRAO,
        "nome_higgsfield": "Fraser",
        "genero": "masculino",
        "descricao": "Tom profissional e técnico",
        "velocidade_recomendada": "+0%",
        "canal_recomendado": ["Intelligentia Nova", "Dark Nature"]
    },
    "relaxamento": {
        "id": VOICE_ID_PADRAO,
        "nome_higgsfield": "Fraser",
        "genero": "masculino",
        "descricao": "Tom calmo para meditação e relaxamento",
        "velocidade_recomendada": "-10%",
        "canal_recomendado": ["AquaZen Relax"]
    },
    "documentario": {
        "id": VOICE_ID_PADRAO,
        "nome_higgsfield": "Fraser",
        "genero": "masculino",
        "descricao": "Narrador padrão para documentários",
        "velocidade_recomendada": "+0%",
        "canal_recomendado": ["Bastidores da História", "Dark Nature"]
    },
    "conspiracao": {
        "id": VOICE_ID_PADRAO,
        "nome_higgsfield": "Fraser",
        "genero": "masculino",
        "descricao": "Tom misterioso para conteúdo conspiracionista",
        "velocidade_recomendada": "-5%",
        "canal_recomendado": ["Projeto Secreto"]
    }
}

# Mapeamento canal → nicho de voz
CANAL_PARA_NICHO: dict[str, str] = {
    "Mente de Aço": "narrativa",
    "Esquina do Medo": "horror",
    "Intelligentia Nova": "tech",
    "AquaZen Relax": "relaxamento",
    "Projeto Secreto": "conspiracao",
    "Dark Nature": "documentario",
    "Bastidores da História": "documentario",
    "Historia Sombria": "horror",
}

# Fallback edge-tts para quando Higgsfield não disponível
VOZES_EDGETTS_PTBR = {
    "narrativa":    {"id": "pt-BR-AntonioNeural",   "nome": "Antonio",   "genero": "M"},
    "horror":       {"id": "pt-BR-FranciscaNeural", "nome": "Francisca", "genero": "F"},
    "tech":         {"id": "pt-BR-AntonioNeural",   "nome": "Antonio",   "genero": "M"},
    "relaxamento":  {"id": "pt-BR-FranciscaNeural", "nome": "Francisca", "genero": "F"},
    "documentario": {"id": "pt-BR-AntonioNeural",   "nome": "Antonio",   "genero": "M"},
    "conspiracao":  {"id": "pt-BR-AntonioNeural",   "nome": "Antonio",   "genero": "M"},
}


# ═══════════════════════════════════════════════════════════════════
#  DATACLASS — PRODUÇÃO DE ÁUDIO
# ═══════════════════════════════════════════════════════════════════

@dataclass
class ProducaoAudio:
    """Representa uma produção de áudio completa no DARK STUDIO AAA."""

    script: str
    canal: str = "Mente de Aço"
    estilo: str = "narrativa"
    voice_id: str = VOICE_ID_PADRAO
    model_id: str = "seed_audio"
    output_path: str = ""
    duracao: float = 0.0
    backend: str = "higgsfield"          # higgsfield | edge-tts | espeak-ng
    custo_creditos: int = 0
    status: str = "pending"              # pending | completed | fallback | failed
    job_id: str = ""
    erro: str = ""
    chars: int = field(default=0)
    ai_generated: bool = True
    ai_disclosure: str = "Produzido com DARK STUDIO AAA — DARK CREATIVE LAB"

    def __post_init__(self):
        if self.chars == 0:
            self.chars = len(self.script)

    def to_dict(self) -> dict:
        return {
            "script_chars": self.chars,
            "canal": self.canal,
            "estilo": self.estilo,
            "voice_id": self.voice_id,
            "model_id": self.model_id,
            "output_path": self.output_path,
            "duracao_s": self.duracao,
            "backend": self.backend,
            "custo_creditos": self.custo_creditos,
            "status": self.status,
            "job_id": self.job_id,
            "erro": self.erro,
            "ai_generated": self.ai_generated,
            "ai_disclosure": self.ai_disclosure,
        }


# ═══════════════════════════════════════════════════════════════════
#  FUNÇÕES UTILITÁRIAS
# ═══════════════════════════════════════════════════════════════════

def selecionar_voz_higgsfield(canal: str, estilo: str = "narrativa") -> str:
    """
    Retorna o voice_id Higgsfield para o canal/estilo fornecido.

    Args:
        canal: Nome do canal (ex: "Esquina do Medo")
        estilo: Estilo de narração (ex: "horror", "narrativa")

    Returns:
        voice_id string para usar em mcp__Higgsfield__generate_audio
    """
    # Resolver nicho pelo canal primeiro
    nicho = CANAL_PARA_NICHO.get(canal, estilo)

    # Buscar voz pelo nicho
    voz = VOZES_HIGGSFIELD_PTBR.get(nicho) or VOZES_HIGGSFIELD_PTBR.get(estilo)
    if voz:
        return voz["id"]

    return VOICE_ID_PADRAO


def selecionar_voz_edgetts(canal: str, estilo: str = "narrativa") -> str:
    """
    Retorna o voice_id edge-tts para fallback.

    Returns:
        voice_id string para edge-tts (ex: "pt-BR-AntonioNeural")
    """
    nicho = CANAL_PARA_NICHO.get(canal, estilo)
    voz = VOZES_EDGETTS_PTBR.get(nicho) or VOZES_EDGETTS_PTBR.get(estilo)
    if voz:
        return voz["id"]
    return "pt-BR-AntonioNeural"


def estimar_custo_audio(chars: int, modelo: str = "seed_audio") -> dict:
    """
    Estima custo em créditos para gerar áudio.

    Args:
        chars: Número de caracteres do script
        modelo: Modelo Higgsfield a usar

    Returns:
        dict com custo estimado e info
    """
    modelo_info = MODELOS_HIGGSFIELD_AUDIO.get(modelo, MODELOS_HIGGSFIELD_AUDIO["seed_audio"])

    # Estimativa: ~15 chars/segundo de áudio, 2 créditos/minuto
    duracao_estimada_s = chars / 15
    duracao_min = duracao_estimada_s / 60
    custo = int(duracao_min * modelo_info.get("custo_estimado_por_minuto", 2))

    return {
        "chars": chars,
        "duracao_estimada_s": round(duracao_estimada_s, 1),
        "duracao_estimada_min": round(duracao_min, 2),
        "custo_estimado_creditos": custo,
        "modelo": modelo,
        "gratuito_com_free_gens": modelo_info.get("use_free_gens", False),
        "nota": "use_free_gens=True tenta geração gratuita; fallback edge-tts se indisponível"
    }


def construir_contrato_mcp_audio(
    script: str,
    canal: str = "Mente de Aço",
    estilo: str = "narrativa",
    output_path: str = ""
) -> dict:
    """
    Constrói o contrato JSON completo para chamada MCP Higgsfield generate_audio.

    O orquestrador Claude usa este contrato para chamar:
    mcp__Higgsfield__generate_audio(**contrato["params_mcp"])

    Returns:
        dict com params_mcp, fallback_plan, estimativas
    """
    voice_id = selecionar_voz_higgsfield(canal, estilo)
    edge_voice = selecionar_voz_edgetts(canal, estilo)
    custo_info = estimar_custo_audio(len(script))

    return {
        "agent": "AUDIO_MASTER",
        "backend": "higgsfield",
        "params_mcp": {
            "tool": "mcp__Higgsfield__generate_audio",
            "text": script,
            "voice_id": voice_id,
            "voice_type": "preset",
            "model": "seed_audio",
            # NOTA: use_free_gens=True NÃO funciona para seed_audio (apenas Isekai).
            # seed_audio requer créditos pagos. Com 0 créditos → erro de faturamento.
            # Orquestrador deve detectar erro e ativar fallback edge-tts.
            "use_unlim": False,  # usar créditos (não free_gens)
        },
        "aviso_creditos": (
            "seed_audio REQUER créditos Higgsfield (plano pago). "
            "Com 0 créditos a chamada MCP falhará — fallback automático para edge-tts."
        ),
        "params_fallback_edgetts": {
            "tool": "edge-tts (dark_tube_engine/core/tts_engine.py)",
            "voice_id": edge_voice,
            "rate": "+0%",
            "volume": "+0%",
        },
        "params_fallback_espeak": {
            "tool": "tools/dark_tts.py:script_to_wav()",
            "style": "horror" if estilo == "horror" else "mind",
        },
        "output_path": output_path,
        "canal": canal,
        "estilo": estilo,
        "custo": custo_info,
        "ai_generated": True,
        "ai_disclosure": "Produzido com DARK STUDIO AAA — DARK CREATIVE LAB",
    }


# ═══════════════════════════════════════════════════════════════════
#  CONTRATO HIGGSFIELD AUDIO — DARK MANAGER
# ═══════════════════════════════════════════════════════════════════

CONTRATO_HIGGSFIELD_AUDIO = {
    "schema_version": "1.0",
    "agent": "AUDIO_MASTER",
    "backend_primario": "higgsfield",
    "backends_fallback": ["edge-tts", "espeak-ng"],

    "input_schema": {
        "script": "string — texto completo em PT-BR (até 5000 chars)",
        "canal": "string — nome do canal DARK STUDIO",
        "estilo": "string — narrativa|horror|tech|relaxamento|documentario|conspiracao",
        "voice_id": "string? — override do voice_id Higgsfield (opcional)",
        "output_path": "string? — caminho de saída (MP3 ou WAV)",
    },

    "output_schema": {
        "audio_path": "string — caminho do arquivo gerado",
        "job_id": "string — ID do job Higgsfield (se usado)",
        "duracao_s": "float — duração em segundos",
        "custo_creditos": "int — créditos gastos (0 com use_free_gens)",
        "backend": "string — higgsfield|edge-tts|espeak-ng",
        "status": "string — completed|fallback|failed",
        "ai_generated": True,
        "ai_disclosure": "Produzido com DARK STUDIO AAA — DARK CREATIVE LAB",
    },

    "vozes_por_canal": {
        canal: {
            "higgsfield": VOZES_HIGGSFIELD_PTBR.get(nicho, {}).get("nome_higgsfield", "Fraser"),
            "edge_tts": VOZES_EDGETTS_PTBR.get(nicho, {}).get("id", "pt-BR-AntonioNeural"),
        }
        for canal, nicho in CANAL_PARA_NICHO.items()
    },

    "regras_cascata": [
        "1. Tentar Higgsfield seed_audio (REQUER créditos pagos; sem use_free_gens)",
        "2. Se falhar (0 créditos, erro de faturamento): usar edge-tts (online, grátis, ilimitado)",
        "3. Se edge-tts falhar (sem rede): usar espeak-ng local (offline, grátis, sempre disponível)",
        "4. Se tudo falhar: retornar erro com script salvo para retry manual",
        "NOTA 2026-12: Higgsfield free_gens só para Isekai/cameo; seed_audio = pago",
    ],

    "integracao_dark_manager": {
        "trigger": "DARK MANAGER chama AUDIO MASTER com tarefa='narrar'",
        "contrato_entrada": {"tarefa": "narrar", "payload": {"script": "...", "canal": "..."}},
        "contrato_saida": {"status": "completed", "audio_path": "...", "backend": "..."},
    },
}


if __name__ == "__main__":
    # Quick self-test
    print("=== DARK AUDIO HIGGSFIELD BRIDGE ===")

    # Test voz por canal
    for canal in ["Mente de Aço", "Esquina do Medo", "AquaZen Relax"]:
        voice = selecionar_voz_higgsfield(canal)
        edge = selecionar_voz_edgetts(canal)
        print(f"  {canal}: Higgsfield={voice[:8]}... | edge-tts={edge}")

    # Test estimativa
    script_teste = "Este é um teste de estimativa de custo de áudio para o DARK STUDIO AAA."
    custo = estimar_custo_audio(len(script_teste))
    print(f"\nEstimativa para '{script_teste[:40]}...':")
    print(f"  {custo['duracao_estimada_s']:.1f}s | {custo['custo_estimado_creditos']} créditos")
    print(f"  Gratuito com free_gens: {custo['gratuito_com_free_gens']}")

    # Test contrato MCP
    contrato = construir_contrato_mcp_audio(
        script=script_teste,
        canal="Esquina do Medo",
        estilo="horror",
        output_path="/tmp/test_horror.mp3"
    )
    print(f"\nContrato MCP para Esquina do Medo:")
    print(json.dumps(contrato["params_mcp"], indent=2, ensure_ascii=False))
    print("\nOK — dark_audio_higgsfield bridge pronto")
