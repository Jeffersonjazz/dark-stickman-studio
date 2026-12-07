# Higgsfield Audio Integration Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Integrar Higgsfield como motor primário de TTS no DARK STUDIO AAA, substituindo ElevenLabs (bloqueado por fatura), com fallback em cascata: Higgsfield seed_audio → edge-tts → espeak-ng.

**Architecture:** `core/dark_audio_higgsfield.py` define o bridge Higgsfield (espelhando `dark_higgsfield_bridge.py` para imagens). `dark_tube_engine/agents/audio_master.py` orquestra a cascata. As chamadas MCP ao Higgsfield (`mcp__Higgsfield__generate_audio`) só ocorrem em nível de sessão Claude — o Python documenta o contrato mas não faz as chamadas diretamente.

**Tech Stack:** Higgsfield MCP (seed_audio v1.0, model `seed_audio`), edge-tts (pt-BR-AntonioNeural / FranciscaNeural), espeak-ng via ctypes (`tools/dark_tts.py`), FFmpeg para montagem de MP4.

**Spec:** `docs/superpowers/specs/` (approach C aprovada pelo usuário via "continue")

## Global Constraints

- Não quebrar o pipeline existente: `tools/dark_tts.py` (espeak-ng) e `dark_tube_engine/agents/audio_master.py` (edge-tts) devem continuar funcionando
- Voz Higgsfield recomendada para PT-BR: Fraser (`6705e465-7b52-5915-a1d8-b1222885e01d`) para narrativa/documentário; Holden para horror
- Modelo Higgsfield: `seed_audio` (ByteDance Seed Audio 1.0) — multilíngue, aceita texto PT-BR
- `use_free_gens=True` sempre, `max_credits=0` para evitar cobranças no plano gratuito
- Manter compatibilidade com contrato JSON do DARK MANAGER
- Espelhar estrutura de `core/dark_higgsfield_bridge.py` para consistência

## Review Focus

1. Higgsfield com 0 créditos + use_free_gens=True → fallback automático para edge-tts sem erro
2. Texto PT-BR com acentos (ã, ç, ê) → encoding UTF-8 correto nas chamadas Higgsfield e espeak-ng
3. voice_id inválido para canal não mapeado → default para Fraser sem exceção
4. Arquivo de áudio Higgsfield (URL temporária) → download concluído antes do FFmpeg montar MP4
5. edge-tts sem rede → fallback imediato para espeak-ng local sem timeout

---

### Task 1: Criar core/dark_audio_higgsfield.py

**Files:**
- Create: `core/dark_audio_higgsfield.py`

**Interfaces:**
- Consumes: nada de tasks anteriores
- Produces:
  - `MODELOS_HIGGSFIELD_AUDIO: dict` — specs dos modelos de áudio
  - `VOZES_HIGGSFIELD_PTBR: dict` — mapeamento nicho→voice_id
  - `ProducaoAudio` dataclass com campos: `script`, `canal`, `voice_id`, `model_id`, `output_path`, `duracao`, `backend`, `custo_creditos`, `status`, `job_id`
  - `estimar_custo_audio(chars: int) -> dict`
  - `selecionar_voz_higgsfield(canal: str, estilo: str) -> str`
  - `CONTRATO_HIGGSFIELD_AUDIO: dict` — JSON contract para DARK MANAGER

- [ ] **Step 1: Escrever core/dark_audio_higgsfield.py**

Implementar com:
```python
# MODELOS_HIGGSFIELD_AUDIO
MODELOS_HIGGSFIELD_AUDIO = {
    "seed_audio": {
        "id": "seed_audio",
        "nome": "ByteDance Seed Audio 1.0",
        "descricao": "Multilíngue, aceita PT-BR, qualidade natural",
        "custo_por_1000_chars": 5,  # estimativa créditos
        "max_chars": 5000,
        "latencia": "30-90s",
        "idiomas": ["pt-BR", "en-US", "es", "fr", "de"],
        "use_free_gens": True,
    }
}

# VOZES_HIGGSFIELD_PTBR — mapeamento nicho → voice_id Higgsfield
VOZES_HIGGSFIELD_PTBR = {
    "narrativa": {
        "id": "6705e465-7b52-5915-a1d8-b1222885e01d",
        "nome": "Fraser",
        "genero": "masculino",
        "canal_recomendado": "Mente de Aço, Bastidores da História"
    },
    "horror": {
        "id": "holden-voice-id",  # substituir com ID real após list_voices
        "nome": "Holden",
        "genero": "masculino",
        "canal_recomendado": "Esquina do Medo, Projeto Secreto"
    },
    "tech": {
        "id": "6705e465-7b52-5915-a1d8-b1222885e01d",
        "nome": "Fraser",
        "genero": "masculino",
        "canal_recomendado": "Intelligentia Nova"
    },
    "relaxamento": {
        "id": "emmet-voice-id",  # substituir com ID real
        "nome": "Emmett",
        "genero": "masculino",
        "canal_recomendado": "AquaZen Relax"
    }
}

# ProducaoAudio dataclass
@dataclass
class ProducaoAudio:
    script: str
    canal: str = ""
    voice_id: str = "6705e465-7b52-5915-a1d8-b1222885e01d"
    model_id: str = "seed_audio"
    output_path: str = ""
    duracao: float = 0.0
    backend: str = "higgsfield"
    custo_creditos: int = 0
    status: str = "pending"
    job_id: str = ""
    erro: str = ""
    ai_disclosure: str = "Produzido com DARK STUDIO AAA — DARK CREATIVE LAB"
    
    def to_dict(self) -> dict: ...

# selecionar_voz_higgsfield(canal, estilo) -> voice_id str
# estimar_custo_audio(chars) -> {"custo_estimado": N, "modelo": "seed_audio", "gratuito": bool}
# CONTRATO_HIGGSFIELD_AUDIO schema
```

- [ ] **Step 2: Verificar sintaxe**

```bash
cd /home/claude/dark-stickman-studio && python3 -c "from core.dark_audio_higgsfield import MODELOS_HIGGSFIELD_AUDIO, VOZES_HIGGSFIELD_PTBR, ProducaoAudio, selecionar_voz_higgsfield, estimar_custo_audio; print('OK')"
```
Expected: `OK`

- [ ] **Step 3: Commit Task 1**

```bash
git add core/dark_audio_higgsfield.py
git commit -m "feat(audio): add dark_audio_higgsfield bridge — Higgsfield seed_audio PT-BR integration

Co-Authored-By: Claude Sonnet 4.6 <noreply@anthropic.com>
Claude-Session: https://claude.ai/code/session_01WbhYfhPr2W2GmecyxAZKNU"
```

---

### Task 2: Atualizar dark_tube_engine/agents/audio_master.py

**Files:**
- Modify: `dark_tube_engine/agents/audio_master.py`

**Interfaces:**
- Consumes: `VOZES_HIGGSFIELD_PTBR`, `ProducaoAudio`, `selecionar_voz_higgsfield` de `core.dark_audio_higgsfield`
- Produces: `AudioMasterAgent` com métodos:
  - `gerar_narração_higgsfield(payload) -> dict` — documenta o contrato MCP, retorna `{"status": "mcp_required", "contrato_mcp": {...}}`
  - `gerar_narração(payload) -> dict` — cascata completa com Higgsfield como primário
  - `executar(contrato) -> dict` — inalterado na assinatura, agora usa cascata

- [ ] **Step 4: Adicionar imports e método gerar_narração_higgsfield**

Adicionar ao topo do arquivo:
```python
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))
try:
    from core.dark_audio_higgsfield import (
        VOZES_HIGGSFIELD_PTBR, ProducaoAudio, 
        selecionar_voz_higgsfield, estimar_custo_audio
    )
    HIGGSFIELD_AUDIO_AVAILABLE = True
except ImportError:
    HIGGSFIELD_AUDIO_AVAILABLE = False
```

Adicionar método `gerar_narração_higgsfield(self, payload: dict) -> dict`:
```python
def gerar_narração_higgsfield(self, payload: dict) -> dict:
    """
    Documenta o contrato MCP para Higgsfield generate_audio.
    As chamadas MCP reais ocorrem em nível de sessão Claude.
    Retorna contrato JSON para o orquestrador.
    """
    script = payload.get("script", "")
    canal = payload.get("canal", "Mente de Aço")
    voice_id = selecionar_voz_higgsfield(canal, "narrativa")
    
    return {
        "status": "mcp_required",
        "backend": "higgsfield",
        "contrato_mcp": {
            "tool": "mcp__Higgsfield__generate_audio",
            "params": {
                "text": script,
                "voice_id": voice_id,
                "model": "seed_audio",
                "use_free_gens": True,
                "max_credits": 0
            }
        },
        "voice_id": voice_id,
        "custo": "GRATUITO (use_free_gens=True)",
        "fallback": "edge-tts se Higgsfield falhar",
        "ai_disclosure": "Produzido com DARK STUDIO AAA — DARK CREATIVE LAB"
    }
```

- [ ] **Step 5: Atualizar gerar_narração para cascata Higgsfield→edge-tts→espeak-ng**

Modificar `gerar_narração(self, payload: dict) -> dict`:
```python
def gerar_narração(self, payload: dict) -> dict:
    # 1. Tentar Higgsfield (orquestrador MCP, retorna contrato)
    if HIGGSFIELD_AUDIO_AVAILABLE:
        hig_contrato = self.gerar_narração_higgsfield(payload)
        # Retorna o contrato para o nível MCP executar
        # Se já temos audio_path no payload (Higgsfield já executou), pular
        if "audio_path" not in payload:
            resultado = hig_contrato
            resultado["agente"] = self.AGENT_ID
            return resultado
    
    # 2. edge-tts (original)
    return self._gerar_edge_tts(payload)

def _gerar_edge_tts(self, payload: dict) -> dict:
    """Fallback edge-tts (código original de gerar_narração)"""
    # ... código edge-tts existente ...
```

- [ ] **Step 6: Verificar sintaxe do audio_master.py atualizado**

```bash
python3 -c "from dark_tube_engine.agents.audio_master import AudioMasterAgent; a = AudioMasterAgent(); print(a.status())"
```
Expected: dict com `tts_disponivel: True`

- [ ] **Step 7: Commit Task 2**

```bash
git add dark_tube_engine/agents/audio_master.py
git commit -m "feat(audio): AudioMasterAgent — Higgsfield-first cascade + edge-tts fallback

Co-Authored-By: Claude Sonnet 4.6 <noreply@anthropic.com>
Claude-Session: https://claude.ai/code/session_01WbhYfhPr2W2GmecyxAZKNU"
```

---

### Task 3: Testar geração de áudio via Higgsfield MCP + fallback

**Files:**
- Create (temp): `/tmp/test_higgsfield_audio.py` (não commitar)

**Interfaces:**
- Consumes: `mcp__Higgsfield__generate_audio` (nível sessão), `AudioMasterAgent`
- Produces: arquivo WAV/MP3 em `outputs/audio/` ou `tools/dark_tts_output.wav`

- [ ] **Step 8: Verificar generate_audio com use_free_gens**

Chamar via MCP:
```
mcp__Higgsfield__generate_audio(
    text="Bem-vindo ao DARK STUDIO AAA. Narração Higgsfield ativa.",
    voice_id="6705e465-7b52-5915-a1d8-b1222885e01d",
    model="seed_audio",
    use_free_gens=True,
    max_credits=0
)
```
Expected: job_id retornado OU erro "no free gens remaining"

- [ ] **Step 9: Se Higgsfield falhar, testar espeak-ng fallback**

```bash
python3 -c "
from tools.dark_tts import text_to_wav
path, dur = text_to_wav('Teste de fallback espeak-ng no DARK STUDIO.', '/tmp/test_espeak.wav')
import os; print(f'OK: {os.path.getsize(path)} bytes, {dur:.1f}s')
"
```
Expected: `OK: NNNNN bytes, N.Ns`

- [ ] **Step 10: Verificar cascata completa no AudioMasterAgent**

```bash
python3 -c "
import sys; sys.path.insert(0, '.')
from dark_tube_engine.agents.audio_master import AudioMasterAgent
a = AudioMasterAgent()
r = a.executar({'tarefa': 'narrar', 'payload': {'script': 'Teste da cascata Higgsfield.', 'canal': 'Mente de Aço'}})
print(r.get('status'), r.get('backend'), r.get('agente'))
"
```
Expected: `mcp_required higgsfield audio_master` (ou `completed edge-tts audio_master` se fallback)
