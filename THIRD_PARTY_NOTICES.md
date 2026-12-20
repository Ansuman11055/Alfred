# Third-party components

Alfred uses these components. Each keeps its own license. Check every license again before
selling Alfred, in particular the model licenses.

| Component | Used for | License |
|---|---|---|
| OpenJarvis (Stanford, pinned commit) | agent server, tools framework | Apache 2.0 |
| three.js r128 (`hud/web/vendor`) | 3D reactor core and hologram | MIT |
| Ollama | runs the local language model | MIT |
| Gemma 4 E4B (default model) | Alfred's brain | Gemma Terms of Use (check commercial terms) |
| faster-whisper / Whisper models | speech to text | MIT |
| Piper and Piper voices | text to speech | MIT (engine); each voice has its own license |
| openWakeWord, Silero VAD | voice activity, kill phrase | Apache 2.0 / MIT |
| sherpa-onnx, WeSpeaker ResNet34 | voice ID | Apache 2.0 / CC BY 4.0 (check) |
| FastAPI, uvicorn, httpx, psutil, pywin32, sounddevice, numpy | services | MIT / BSD / PSF |
| Open-Meteo | weather | free API, attribution required (CC BY 4.0) |
| Google News RSS | headlines | Google terms |

Python package versions are pinned in `uv.lock`.

## Earth view (HUD)
- `hud/web/vendor/earth-blue-marble.jpg`: NASA Blue Marble imagery (NASA Earth Observatory, public domain), taken from the three-globe package examples (MIT, https://github.com/vasturiano/three-globe).
- Earthquake data: U.S. Geological Survey Earthquake Hazards Program API (public domain).
- Weather and place search: Open-Meteo (CC BY 4.0).
