# Music Processor

A local web app to upload audio files, separate vocals and instrumentals, and download the results. Built with Python and Streamlit. Uses Spleeter or Demucs for source separation. Prompts for LLM (Google Gemma 4 31B) details if needed.

## Features
- Upload audio files (voice clips)
- Separate human voice (vocals) and music (instrumental)
- Download both output files
- LLM integration prompt if required

## How to Run
1. Install requirements: `pip install -r requirements.txt`
2. Run the app: `streamlit run app.py`

## Requirements
- Python 3.8+
- Streamlit
- Spleeter or Demucs

## Notes
- For LLM-based separation, provide Google Gemma 4 31B details when prompted.
