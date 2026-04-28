# 🎙️ Music Processor Ultra

**Version: 1.0.0**

Professional-grade audio source separation for vocals and instrumentals. Music Processor Ultra combines advanced AI models, intelligent routing, and adaptive post-processing to deliver clean stems with studio-quality results.

---

## 🚀 What It Does

- Separates mixed audio into **vocals** and **instrumental** stems
- Supports **MP3, WAV, OGG, FLAC**
- Provides 3 modes:
  - **Standard (Fast)** – MDX-Extra for quick results
  - **Balanced (Auto)** – smart model selection using 4 audio features
  - **Advanced (Highest Quality)** – BS-RoFormer + HTDemucs FT ensemble
- Applies **adaptive bleed-only gating** for cleaner vocals without losing texture
- Uses **parallel subprocess inference** to reduce memory pressure and improve reliability

---

## ✨ Key Enhancements

### Model and Quality Improvements
- **BS-RoFormer** replaces HTDemucs 6S in Advanced mode for 2-stem output
- **Multi-feature routing** in Balanced mode:
  - Spectral centroid
  - Vocal energy
  - Stereo correlation
  - Vocal-band ratio
- **Multi-band vocal confidence** analysis across 4 frequency bands
- **Residual bleed scoring** to select the cleanest output or blend models intelligently
- **Bleed-only spectral gating** keeps vocals natural while removing instrumental contamination

### Performance and Memory
- **Parallel model inference** cuts Advanced mode runtime by ~1.77x
- **Subprocess isolation** releases GPU/RAM fully after each model run
- **Result:** reliable operation on Mac mini 16GB and similar systems

---

## 📊 Performance Summary

| Mode | Time | Peak Memory | Best Use |
|------|------|-------------|----------|
| Standard | ~30s | ≈ 4.1GB | Fast vocal-heavy separation |
| Balanced | ~75s | ≈ 2.9GB | Recommended general use |
| Advanced | ~100s | ≈ 6.3GB | Highest quality studio separation |

---

## 🧬 Installation

### Requirements
- Python **3.9+**
- macOS, Linux, or Windows
- **8GB RAM minimum** (16GB recommended)
- Optional: CUDA-compatible GPU for faster inference

### Setup

```bash
# Clone the repository
git clone https://github.com/theonekik/music-processor-ultra.git
cd music-processor-ultra

# Create and activate a virtual environment
python3 -m venv venv
source venv/bin/activate   # macOS/Linux
# venv\Scripts\activate  # Windows

# Upgrade pip
pip install --upgrade pip

# Install dependencies
pip install -r requirements.txt
```

### Run the App

```bash
streamlit run app.py
```

Open **http://localhost:8501** in your browser.

---

## 🧩 Usage Guide

### Standard Mode (Fast)
- Best for quick processing and vocal-heavy clips
- Uses MDX-Extra
- Fastest option with good separation

### Balanced Mode (Auto)
- Recommended for most files
- Uses multi-feature audio analysis
- Automatically selects MDX-Extra or HTDemucs FT

### Advanced Mode (Highest Quality)
- Best for production-quality separation
- Runs BS-RoFormer and HTDemucs FT in parallel
- Uses confidence and bleed scoring to choose or blend outputs

### Sidebar Controls
- **Processing Mode**: Choose separation quality and speed
- **Cleaning Strength**: 1.0-5.0
- **Harmonic Preservation**: Keeps vocals from sounding thin

---

## 🧠 Technical Overview

### Balanced mode routing

The app analyzes the uploaded file using:
- Spectral centroid
- Vocal energy in the 300Hz–8000Hz band
- Stereo correlation
- Vocal-band energy ratio

Then it chooses the optimal model based on the audio profile.

### Advanced mode processing

1. Parallel inference with **BS-RoFormer** and **HTDemucs FT**
2. Multi-band vocal confidence scoring
3. Residual bleed scoring for both outputs
4. Select the best stem or blend both models
5. Apply adaptive bleed-only gating

### Memory and performance
- Each model runs in an isolated subprocess
- GPU/RAM frees completely after inference
- Strategic garbage collection keeps memory stable

---

## 📦 Project Files

- `app.py` – Main Streamlit application
- `requirements.txt` – Python dependencies
- `README.md` – This file
- `CODE_CHANGES.md` – Developer reference
- `ENHANCEMENTS.md` – Technical details
- `ENHANCEMENT_SUMMARY.md` – User-facing enhancement summary
- `PROJECT_COMPLETION_REPORT.md` – Executive project report
- `IMPLEMENTATION_CHECKLIST.md` – Task validation checklist

---

## 🧪 Troubleshooting

### Dependency issues
```bash
pip install -r requirements.txt --force-reinstall
```

### Demucs not found
```bash
pip install demucs --upgrade
```

### Memory issues
- Use `Balanced` or `Standard` mode instead of `Advanced`
- Close other memory-heavy apps
- Reduce audio length

### Thin or robotic vocals
- Enable **Harmonic Preservation**
- Lower **Cleaning Strength**

---

## 📄 License

This project is licensed under the MIT License. See the `LICENSE` file for details.

---

## 📈 Version History

### v1.0.0
- Initial production-ready release
- Smart routing, advanced ensemble processing, multi-band scoring, and adaptive bleed removal

---

## 🙏 Acknowledgments

- **Demucs** for source separation research
- **Librosa** for audio analysis
- **Streamlit** for making the UI simple and interactive

---

**Music Processor Ultra** – built for modern audio separation needs.
