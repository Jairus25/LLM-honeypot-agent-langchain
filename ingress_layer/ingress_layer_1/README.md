# Voice Ingress Layer

## Overview

This module implements the voice-based ingress layer for the Agentic AI Honeypot system. It enables real-time voice interactions, speech transcription, AI-generated responses, and structured metadata collection for downstream scam analysis.

## Components

### live_voice_test.py

A local voice-call simulator used for testing the honeypot without requiring a real phone connection.

#### Features

* Microphone-based audio input
* Faster-Whisper speech-to-text transcription
* Automatic language detection

  * English (EN)
  * Hindi (HI)
  * Tamil (TA)
  * Bengali (BN)
* Voice Activity Detection (VAD)
* Ollama-powered conversation generation
* Indic Parler-TTS voice responses
* Structured metadata generation
* JSON export of call sessions

### real_time_call.py

A WebSocket-based server designed for future integration with VoIP providers such as Twilio, LiveKit, or other telephony platforms.

#### Features

* Real-time call handling
* Multi-session support
* Persistent conversation memory
* Structured metadata logging
* Session isolation
* Metadata export on disconnect

## Metadata Structure

The ingress layer records each conversation turn with:

```json
{
  "turn_index": 0,
  "timestamp": "2025-01-01T00:00:00Z",
  "speaker": "scammer",
  "text": "Hello",
  "language": "en",
  "confidence": 0.98
}
```

## Requirements

Install dependencies:

```bash
pip install -r requirements.txt
```

Install Parler-TTS:

```bash
pip install git+https://github.com/huggingface/parler-tts.git
```

Pull the Ollama model:

```bash
ollama pull qwen2.5:3b
```

## Workflow

Voice Input
↓
Speech-to-Text (Whisper)
↓
Language Detection
↓
Ollama Response Generation
↓
Text-to-Speech
↓
Metadata Collection
↓
JSON Export
↓
Scam Signal Engine

## Output

The generated metadata file acts as the handoff point for downstream layers responsible for scam detection, signal analysis, and decision-making.

## Future Work

* Twilio integration
* LiveKit integration
* Additional language support
* Enhanced scam signal extraction
* Real-time suspicion scoring
