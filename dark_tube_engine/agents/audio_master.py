"""
DARK TUBE ENGINE — AGENTE AUDIO MASTER v2.0
Narração, mixagem, tratamento e masterização

CASCATA DE BACKENDS (ordem de prioridade):
  1. Higgsfield seed_audio (use_free_gens=True) — qualidade neural, multilíngue PT-BR
  2. edge-tts (pt-BR-AntonioNeural / FranciscaNeural) — GRATUITO, ilimitado
  3. espeak-ng local (tools/dark_tts.py) — ZERO CUSTO, funciona offline

ai_generated: True
ai_disclosure: Produzido com DARK STUDIO AAA — DARK CREATIVE LAB
"""
import sys
import asyncio
from pathlib import Path

# Garantir que dark_tube_engine/ seja encontrada para core.tts_engine
_AGENT_DIR = Path(__file__).parent
_ENGINE_DIR = _AGENT_DIR.parent          # dark_tube_engine/
_ROOT       = _ENGINE_DIR.parent         # /home/claude/dark-stickman-studio/

sys.path.insert(0, str(_ENGINE_DIR))     # dark_tube_engine/ → encontra core.tts_engine

from core.tts_engine import gerar_voiceover, listar_vozes, VOZES_PTBR, gerar_voiceover_sync

# Importar bridge Higgsfield via importlib (evita conflito de nome com dark_tube_engine/core/)
def _load_module_from_file(name: str, file_path) -> object:
    """Carrega módulo pelo caminho absoluto, registra em sys.modules."""
    import importlib.util as _ilu
    spec = _ilu.spec_from_file_location(name, str(file_path))
    mod = _ilu.module_from_spec(spec)
    sys.modules[name] = mod        # registrar ANTES do exec_module
    spec.loader.exec_module(mod)
    return mod

try:
    _hig = _load_module_from_file(
        "dark_audio_higgsfield_bridge",
        _ROOT / "core" / "dark_audio_higgsfield.py"
    )
    VOZES_HIGGSFIELD_PTBR        = _hig.VOZES_HIGGSFIELD_PTBR
    ProducaoAudio                = _hig.ProducaoAudio
    selecionar_voz_higgsfield    = _hig.selecionar_voz_higgsfield
    selecionar_voz_edgetts       = _hig.selecionar_voz_edgetts
    construir_contrato_mcp_audio = _hig.construir_contrato_mcp_audio
    estimar_custo_audio          = _hig.estimar_custo_audio
    CANAL_PARA_NICHO             = _hig.CANAL_PARA_NICHO
    HIGGSFIELD_AUDIO_AVAILABLE   = True
except Exception as _e:
    HIGGSFIELD_AUDIO_AVAILABLE = False

# Importar espeak-ng fallback local via importlib (mesmo padrão)
try:
    _tts = _load_module_from_file(
        "dark_tts_local",
        _ROOT / "tools" / "dark_tts.py"
    )
    script_to_wav    = _tts.script_to_wav
    text_to_wav      = _tts.text_to_wav
    ESPEAK_AVAILABLE = True
except Exception:
    ESPEAK_AVAILABLE = False


class AudioMasterAgent:
    """
    AGENTE AUDIO MASTER v2.0 — Narração e pós-produção de áudio

    Cascata automática:
      1. Higgsfield seed_audio (via contrato MCP — executado pelo orquestrador Claude)
      2. edge-tts Microsoft Neural TTS (online, grátis, PT-BR)
      3. espeak-ng local (offline, grátis, funciona sempre)

    O método gerar_narração_higgsfield() retorna o CONTRATO MCP.
    Cabe ao orquestrador Claude executar mcp__Higgsfield__generate_audio
    com os parâmetros do contrato, fazer polling com jobs_wait e
    baixar o áudio resultante antes de montar o vídeo.
    """

    AGENT_ID = "audio_master"
    VERSION = "2.0.0"

    def executar(self, contrato: dict) -> dict:
        tarefa = contrato.get("tarefa", "")
        payload = contrato.get("payload", {})

        if "narrar" in tarefa or "voiceover" in tarefa or "tts" in tarefa:
            return self.gerar_narração(payload)
        elif "vozes" in tarefa or "listar" in tarefa:
            return asyncio.run(self.listar_vozes_disponiveis())
        elif "contrato" in tarefa or "higgsfield" in tarefa:
            # Retornar apenas o contrato MCP sem executar edge-tts
            return self.gerar_narração_higgsfield(payload)
        else:
            return {"status": "erro", "mensagem": f"Tarefa não reconhecida: {tarefa}"}

    def gerar_narração_higgsfield(self, payload: dict) -> dict:
        """
        Constrói o contrato MCP para Higgsfield generate_audio.

        As chamadas MCP reais (mcp__Higgsfield__generate_audio e jobs_wait)
        ocorrem em nível de sessão Claude — este método documenta os
        parâmetros exatos para o orquestrador executar.

        Returns:
            dict com status="mcp_required" e contrato_mcp completo
        """
        script = payload.get("script", "")
        canal = payload.get("canal", "Mente de Aço")
        estilo = payload.get("estilo", "narrativa")
        output_path = payload.get("output_path", "outputs/audio/narration.mp3")

        if not HIGGSFIELD_AUDIO_AVAILABLE:
            return {
                "status": "unavailable",
                "erro": "dark_audio_higgsfield bridge não disponível",
                "fallback": "edge-tts",
                "agente": self.AGENT_ID
            }

        contrato = construir_contrato_mcp_audio(
            script=script,
            canal=canal,
            estilo=estilo,
            output_path=output_path
        )

        return {
            "status": "mcp_required",
            "instrucao": (
                "Execute: mcp__Higgsfield__generate_audio(**contrato_mcp['params_mcp']), "
                "depois jobs_wait(job_ids=[job_id], timeout_seconds=120), "
                "baixe a URL de áudio e passe o caminho local como audio_path"
            ),
            "contrato_mcp": contrato,
            "voice_higgsfield": selecionar_voz_higgsfield(canal, estilo),
            "voice_edgetts_fallback": selecionar_voz_edgetts(canal, estilo),
            "custo_estimado": estimar_custo_audio(len(script)),
            "agente": self.AGENT_ID,
            "ai_disclosure": "Produzido com DARK STUDIO AAA — DARK CREATIVE LAB"
        }

    def gerar_narração(self, payload: dict) -> dict:
        """
        Gera narração usando cascata completa.

        Para Higgsfield: retorna contrato MCP para o orquestrador.
        Se payload['audio_path'] já existir (Higgsfield já executou):
            → usa o arquivo fornecido diretamente.
        Caso contrário:
            → tenta Higgsfield (retorna contrato MCP)
            → fallback edge-tts (executado aqui)
            → fallback espeak-ng (executado aqui)
        """
        script = payload.get("script", "")
        canal = payload.get("canal", "")
        output_dir = payload.get("output_dir", "outputs/audio")
        output_path = payload.get("output_path", "")
        force_fallback = payload.get("force_fallback", False)  # True para pular Higgsfield

        # === NÍVEL 1: Higgsfield (retorna contrato MCP) ===
        if HIGGSFIELD_AUDIO_AVAILABLE and not force_fallback:
            resultado = self.gerar_narração_higgsfield(payload)
            if resultado.get("status") == "mcp_required":
                # Orquestrador deve executar o MCP e chamar novamente com audio_path
                resultado["agente"] = self.AGENT_ID
                resultado["proximo_passo"] = (
                    "Executar contrato_mcp, depois chamar gerar_narração com "
                    "payload['audio_path'] = caminho_local do áudio baixado"
                )
                return resultado

        # === Se audio_path já fornecido (Higgsfield concluiu fora) ===
        if payload.get("audio_path"):
            return {
                "status": "completed",
                "audio_path": payload["audio_path"],
                "backend": "higgsfield",
                "agente": self.AGENT_ID,
                "custo": "GRATUITO (use_free_gens=True)",
                "ai_disclosure": "Produzido com DARK STUDIO AAA — DARK CREATIVE LAB"
            }

        # === NÍVEL 2: edge-tts (fallback, executado aqui) ===
        voice_id = payload.get("voice_id", "")
        if not voice_id:
            if HIGGSFIELD_AUDIO_AVAILABLE:
                voice_id = selecionar_voz_edgetts(canal, payload.get("estilo", "narrativa"))
            else:
                voice_id = self._selecionar_voz_edgetts_legado(canal)

        rate = payload.get("rate", "+0%")

        resultado = gerar_voiceover_sync(
            script=script,
            voice_id=voice_id,
            output_dir=output_dir
        )
        resultado["agente"] = self.AGENT_ID
        resultado["custo"] = "GRATUITO — edge-tts Microsoft Neural TTS"
        resultado["ai_disclosure"] = "Produzido com DARK STUDIO AAA — DARK CREATIVE LAB"

        # Se edge-tts funcionou, retornar
        if resultado.get("status") in ("completed", "placeholder"):
            return resultado

        # === NÍVEL 3: espeak-ng local (fallback offline) ===
        if ESPEAK_AVAILABLE:
            try:
                from pathlib import Path as _Path
                import os
                _Path(output_dir).mkdir(parents=True, exist_ok=True)
                wav_path = os.path.join(output_dir, "narration_espeak.wav")
                estilo = payload.get("estilo", "mind")
                style = "horror" if estilo == "horror" or "Medo" in canal else "mind"
                path, duracao = script_to_wav(script, wav_path, style=style)
                return {
                    "status": "completed",
                    "audio_path": path,
                    "backend": "espeak-ng",
                    "duracao_s": duracao,
                    "agente": self.AGENT_ID,
                    "custo": "GRATUITO — espeak-ng local offline",
                    "nota": "Qualidade básica; Higgsfield ou edge-tts recomendado para produção",
                    "ai_disclosure": "Produzido com DARK STUDIO AAA — DARK CREATIVE LAB"
                }
            except Exception as e:
                return {
                    "status": "failed",
                    "erro": str(e),
                    "agente": self.AGENT_ID,
                    "ai_disclosure": "Produzido com DARK STUDIO AAA — DARK CREATIVE LAB"
                }

        return {
            "status": "failed",
            "erro": "Nenhum backend TTS disponível",
            "agente": self.AGENT_ID
        }

    def _selecionar_voz_edgetts_legado(self, canal: str) -> str:
        """Mapeamento legado canal → voice_id edge-tts (compatibilidade v1)."""
        nicho_voz_map = {
            "Mente de Aço": "narrativa",
            "Esquina do Medo": "terror",
            "Intelligentia Nova": "tech_ia",
            "Projeto Secreto": "conspiracao",
            "AquaZen Relax": "relaxamento",
            "Dark Nature": "documentario",
            "Historia Sombria": "documentario",
        }
        nicho = nicho_voz_map.get(canal, "narrativa")
        if nicho in VOZES_PTBR:
            return VOZES_PTBR[nicho].get("id", "pt-BR-AntonioNeural")
        return "pt-BR-AntonioNeural"

    async def listar_vozes_disponiveis(self) -> dict:
        vozes = await listar_vozes()
        higgsfield_vozes = list(VOZES_HIGGSFIELD_PTBR.items()) if HIGGSFIELD_AUDIO_AVAILABLE else []
        return {
            "agente": self.AGENT_ID,
            "versao": self.VERSION,
            "total_vozes_edgetts": len(vozes),
            "vozes_edgetts": vozes,
            "vozes_por_nicho_edgetts": VOZES_PTBR,
            "vozes_higgsfield": {k: v["nome_higgsfield"] for k, v in VOZES_HIGGSFIELD_PTBR.items()}
                                 if HIGGSFIELD_AUDIO_AVAILABLE else {},
            "backend_primario": "higgsfield" if HIGGSFIELD_AUDIO_AVAILABLE else "edge-tts",
            "ai_disclosure": "Produzido com DARK STUDIO AAA — DARK CREATIVE LAB"
        }

    def status(self) -> dict:
        """Retorna status de todos os backends disponíveis."""
        backends = []

        # Higgsfield
        if HIGGSFIELD_AUDIO_AVAILABLE:
            backends.append("higgsfield (seed_audio — MCP)")

        # edge-tts
        try:
            import edge_tts
            backends.append("edge-tts (online, GRATUITO)")
            tts_ok = True
        except ImportError:
            try:
                import gtts
                backends.append("gtts (fallback)")
                tts_ok = True
            except ImportError:
                tts_ok = False

        # espeak-ng local
        if ESPEAK_AVAILABLE:
            backends.append("espeak-ng (local, offline)")

        return {
            "agente": self.AGENT_ID,
            "versao": self.VERSION,
            "tts_disponivel": tts_ok or ESPEAK_AVAILABLE,
            "backends_disponiveis": backends,
            "backend_primario": backends[0] if backends else "nenhum",
            "higgsfield_bridge": HIGGSFIELD_AUDIO_AVAILABLE,
            "espeak_local": ESPEAK_AVAILABLE,
            "vozes_configuradas": len(VOZES_PTBR),
            "custo": "GRATUITO — cascata automática",
            "ai_disclosure": "Produzido com DARK STUDIO AAA — DARK CREATIVE LAB"
        }
