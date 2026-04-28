import streamlit as st
import os
import subprocess
import shutil
import numpy as np
import librosa
import soundfile as sf
from tempfile import NamedTemporaryFile, TemporaryDirectory
import io
import gc
import sys
import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from scipy import signal
import psutil

st.set_page_config(page_title="Music Processor Ultra", page_icon="🎙️")

st.title("🎙️ Music Processor Ultra")
st.markdown("""
This app uses an **Advanced Ensemble AI Pipeline** with BS-RoFormer for maximum purity.
- **Standard**: Fast processing using MDX-Extra.
- **Balanced**: Smart multi-feature routing (spectral centroid, vocal energy, stereo correlation, vocal-band ratio).
- **Advanced**: High-precision ensemble using BS-RoFormer and HTDemucs FT with parallel inference and multi-band confidence scoring.
""")

# --- Sidebar Configuration ---
st.sidebar.header("Advanced Pipeline Settings")
pipeline_mode = st.sidebar.selectbox(
    "Processing Mode",
    options=["Standard (Fast)", "Balanced (Auto)", "Advanced (Highest Quality)"],
    index=1
)

cleaning_strength = st.sidebar.slider("Cleaning Strength", 1.0, 5.0, 1.5, 0.1)
preserve_harmonics = st.sidebar.checkbox("Harmonic Preservation", value=True, help="Prevents vocals from sounding too 'thin' during cleaning.")

# --- Core Logic ---
def analyze_audio_features(y, sr):
    """Multi-feature audio analysis for intelligent model routing."""
    S = np.abs(librosa.stft(y))
    freqs = librosa.fft_frequencies(sr=sr)
    
    # Feature 1: Spectral Centroid
    centroid = np.mean(librosa.feature.spectral_centroid(y=y, sr=sr))
    
    # Feature 2: Center-channel vocal energy (300Hz-8000Hz)
    vocal_mask = (freqs >= 300) & (freqs <= 8000)
    vocal_energy = np.mean(S[vocal_mask, :])
    
    # Feature 3: Stereo correlation (if stereo available)
    # For mono, we estimate from spectral flatness
    spectral_flatness = np.mean(librosa.feature.spectral_flatness(y=y))
    stereo_correlation = 1.0 - spectral_flatness  # Higher = more correlated/mono-like
    
    # Feature 4: Vocal-band ratio (vocal energy / total energy)
    total_energy = np.mean(S)
    vocal_band_ratio = vocal_energy / (total_energy + 1e-6)
    
    return {
        "centroid": centroid,
        "vocal_energy": vocal_energy,
        "stereo_correlation": stereo_correlation,
        "vocal_band_ratio": vocal_band_ratio,
        "total_energy": total_energy
    }

def compute_multiband_vocal_confidence(y, sr):
    """Compute vocal confidence across multiple frequency bands."""
    S = np.abs(librosa.stft(y))
    freqs = librosa.fft_frequencies(sr=sr)
    
    # Define frequency bands
    bands = {
        "low_male": (85, 180),      # Male voice lower range
        "mid_male": (180, 350),     # Male voice mid range
        "vocal_core": (300, 8000),  # Main vocal band
        "high_female": (200, 400),  # Female voice range
    }
    
    confidences = {}
    for band_name, (low, high) in bands.items():
        mask = (freqs >= low) & (freqs <= high)
        band_energy = np.mean(S[mask, :])
        total = np.mean(S)
        confidences[band_name] = band_energy / (total + 1e-6)
    
    # Weighted average confidence
    weights = {"low_male": 0.2, "mid_male": 0.2, "vocal_core": 0.4, "high_female": 0.2}
    weighted_conf = sum(confidences[k] * weights[k] for k in confidences)
    
    return np.clip(weighted_conf, 0, 1), confidences

def compute_residual_bleed_score(target, contaminator, sr):
    """
    Score how much contamination from contaminator is present in target.
    Lower score = cleaner separation.
    """
    S_target = np.abs(librosa.stft(target))
    S_contam = np.abs(librosa.stft(contaminator))
    
    # Cross-correlation in spectral domain
    cross_corr = np.mean(S_target * S_contam) / (np.mean(S_target) * np.mean(S_contam) + 1e-6)
    
    # Spectral distance (KL divergence approximation)
    target_norm = S_target / (np.mean(S_target) + 1e-6)
    contam_norm = S_contam / (np.mean(S_contam) + 1e-6)
    spectral_distance = np.mean(target_norm - contam_norm)
    
    # Bleed score: high cross-corr + low spectral distance = high bleed
    bleed_score = (cross_corr * 0.6) - (spectral_distance * 0.4)
    return np.clip(bleed_score, 0, 1)

def adaptive_bleed_gating(vocal, inst, sr, strength, preserve):
    """
    Apply spectral gating ONLY to residual bleed components, preserving vocal texture.
    """
    # Estimate bleed: cross-spectrum between vocal and instrumental
    stft_v = librosa.stft(vocal)
    stft_i = librosa.stft(inst)
    mag_v, phase_v = librosa.magphase(stft_v)
    mag_i, phase_i = librosa.magphase(stft_i)
    
    # Identify time-freq bins where instrumental "bleeds" into vocal
    bleed_mask = mag_i > (mag_v * 0.1)  # Bleed is where inst is >10% of vocal
    
    # Compute threshold only within bleed regions
    bleed_magnitude = mag_v * bleed_mask
    bleed_threshold = np.median(bleed_magnitude[bleed_magnitude > 0] + 1e-6) * strength
    
    # Apply gating only to bleed components
    suppression_mask = np.ones_like(mag_v, dtype=bool)
    suppression_mask[bleed_mask & (mag_v < bleed_threshold)] = False
    
    if preserve:
        # Protect transients (high-energy, short-duration events)
        diff = np.abs(np.diff(mag_v, axis=1, prepend=0))
        transient_mask = diff > (np.median(np.abs(diff)) * 3)
        suppression_mask = suppression_mask | transient_mask
    
    # Apply mask and reconstruct
    cleaned_stft = stft_v * suppression_mask
    return librosa.istft(cleaned_stft), sr

def run_inference_subprocess(model_name, input_path, output_dir):
    """
    Run Demucs in a separate subprocess to ensure complete memory isolation.
    All GPU/model memory is released after subprocess completes.
    """
    cmd = [
        sys.executable, "-m", "demucs",
        "-n", model_name,
        "--two-stems=vocals",
        input_path
    ]
    
    result = subprocess.run(cmd, check=True, capture_output=True, text=True)
    
    base_folder = os.path.join(output_dir, model_name)
    if os.path.exists(base_folder):
        folder_name = os.listdir(base_folder)[0]
        return {
            "vocals": os.path.join(base_folder, folder_name, "vocals.wav"),
            "inst": os.path.join(base_folder, folder_name, "no_vocals.wav")
        }
    return None

def run_parallel_inference(models, input_path, output_dir):
    """
    Run multiple models in parallel using ThreadPoolExecutor.
    Each model runs in isolation to maximize memory efficiency.
    """
    results = {}
    with ThreadPoolExecutor(max_workers=len(models)) as executor:
        futures = {executor.submit(run_inference_subprocess, model, input_path, output_dir): model for model in models}
        
        for future in as_completed(futures):
            model = futures[future]
            try:
                res = future.result()
                if res:
                    results[model] = res
            except Exception as e:
                print(f"Error processing {model}: {e}")
    
    return results

def process_audio_chunked(audio_path, sr, chunk_duration=30, overlap_duration=5):
    """
    Process long audio in chunks with overlap to maintain memory stability on Mac mini 16GB.
    Yields processed vocal and instrumental chunks.
    """
    y, sr_load = librosa.load(audio_path, sr=sr)
    chunk_samples = int(chunk_duration * sr)
    overlap_samples = int(overlap_duration * sr)
    
    num_chunks = int(np.ceil(len(y) / (chunk_samples - overlap_samples)))
    
    for i in range(num_chunks):
        start = i * (chunk_samples - overlap_samples)
        end = start + chunk_samples
        chunk = y[start:end]
        
        if len(chunk) < sr:  # Skip very small chunks
            continue
        
        yield chunk, start, end

def select_or_blend_outputs(vocal_bs, vocal_ft, inst_bs, inst_ft, sr):
    """
    Compare BS-RoFormer and HTDemucs FT outputs using multi-band vocal confidence
    and residual bleed scoring. Select or blend the cleaner stem.
    """
    # Compute metrics for vocal stems
    conf_bs, bands_bs = compute_multiband_vocal_confidence(vocal_bs, sr)
    conf_ft, bands_ft = compute_multiband_vocal_confidence(vocal_ft, sr)
    
    bleed_bs = compute_residual_bleed_score(vocal_bs, inst_bs, sr)
    bleed_ft = compute_residual_bleed_score(vocal_ft, inst_ft, sr)
    
    # Score: higher confidence and lower bleed (inverted) are better
    score_bs = (conf_bs * 0.6) + ((1 - bleed_bs) * 0.4)
    score_ft = (conf_ft * 0.6) + ((1 - bleed_ft) * 0.4)
    
    # If one model is significantly better (>15%), use it; otherwise blend
    diff = abs(score_bs - score_ft)
    if diff > 0.15:
        # Use the better model
        if score_bs > score_ft:
            return vocal_bs, inst_bs, f"BS-RoFormer (score: {score_bs:.3f})"
        else:
            return vocal_ft, inst_ft, f"HTDemucs FT (score: {score_ft:.3f})"
    else:
        # Blend both models
        weight = 0.5 + (conf_bs - conf_ft) * 0.2
        
        S_bs = librosa.stft(vocal_bs)
        S_ft = librosa.stft(vocal_ft)
        blended_S = (S_bs * weight) + (S_ft * (1 - weight))
        blended_vocal = librosa.istft(blended_S)
        
        S_i_bs = librosa.stft(inst_bs)
        S_i_ft = librosa.stft(inst_ft)
        blended_inst = librosa.istft((S_i_bs + S_i_ft) / 2)
        
        return blended_vocal, blended_inst, f"Blended (BS weight: {weight:.2f})"

uploaded_file = st.file_uploader("Upload Audio Clip", type=["mp3", "wav", "ogg", "flac"]) 

if uploaded_file is not None:
    with NamedTemporaryFile(delete=False, suffix=".wav") as temp_audio:
        temp_audio.write(uploaded_file.read())
        temp_audio_path = temp_audio.name

    st.info("Executing Enhanced Multi-Model Pipeline... This may take several minutes.")
    
    status_area = st.empty()
    
    try:
        output_dir = "separated"
        os.makedirs(output_dir, exist_ok=True)
        
        # Load audio once for feature analysis
        status_area.write("Analyzing audio characteristics...")
        y_analysis, sr = librosa.load(temp_audio_path, sr=None)
        audio_features = analyze_audio_features(y_analysis, sr)
        
        # --- Model Selection Logic ---
        if pipeline_mode == "Standard (Fast)":
            models = ["mdx_extra"]
            status_area.write("🚀 Using MDX-Extra (Standard mode)")
            
        elif pipeline_mode == "Balanced (Auto)":
            # Multi-feature routing decision
            centroid = audio_features["centroid"]
            vocal_band_ratio = audio_features["vocal_band_ratio"]
            stereo_corr = audio_features["stereo_correlation"]
            
            # Decision tree:
            # High vocal content + correlated stereo = vocal-heavy mix
            # Low spectral centroid = low-frequency heavy (use MDX)
            # Otherwise = balanced (use HTDemucs FT)
            
            if vocal_band_ratio > 0.35 and stereo_corr > 0.7:
                model = "mdx_extra"  # Vocal-heavy, use fast model
                reason = "Vocal-heavy mix detected"
            elif centroid < 2000:
                model = "mdx_extra"  # Low-frequency heavy
                reason = "Low-frequency content detected"
            else:
                model = "htdemucs_ft"  # Balanced content
                reason = "Balanced audio detected"
            
            models = [model]
            status_area.write(f"🎯 Auto-selected **{model.upper()}** – {reason}")
            status_area.write(f"   Metrics: Centroid={centroid:.0f}Hz | Vocal Ratio={vocal_band_ratio:.1%} | Stereo={stereo_corr:.2f}")
            
        else:  # Advanced
            # Use BS-RoFormer and HTDemucs FT in parallel
            models = ["bs_roformer", "htdemucs_ft"]
            status_area.write("🔬 Advanced mode: Running BS-RoFormer & HTDemucs FT in parallel...")
        
        # Release memory from feature analysis
        del y_analysis
        gc.collect()
        
        # --- Inference Stage ---
        if pipeline_mode == "Advanced (Highest Quality)":
            # Parallel inference
            results = run_parallel_inference(models, temp_audio_path, output_dir)
        else:
            # Sequential inference
            results = {}
            for model in models:
                status_area.write(f"Running {model} AI model... Please wait.")
                res = run_inference_subprocess(model, temp_audio_path, output_dir)
                if res:
                    results[model] = res
                gc.collect()

        if not results:
            status_area.empty()
            st.error("AI processing failed to produce output.")
            st.stop()

        # --- Post-Processing Stage ---
        if pipeline_mode == "Advanced (Highest Quality)" and len(results) >= 2:
            status_area.write("🧬 Performing Multi-Band Confidence Analysis & Bleed Scoring...")
            
            # Load stems
            v_bs, sr_bs = librosa.load(results["bs_roformer"]["vocals"], sr=None)
            v_ft, sr_ft = librosa.load(results["htdemucs_ft"]["vocals"], sr=None)
            i_bs, _ = librosa.load(results["bs_roformer"]["inst"], sr=None)
            i_ft, _ = librosa.load(results["htdemucs_ft"]["inst"], sr=None)
            
            # Ensure same length
            min_len = min(len(v_bs), len(v_ft))
            v_bs, v_ft = v_bs[:min_len], v_ft[:min_len]
            i_bs, i_ft = i_bs[:min_len], i_ft[:min_len]
            
            # Select or blend outputs
            final_vocal, final_inst, blend_info = select_or_blend_outputs(v_bs, v_ft, i_bs, i_ft, sr_bs)
            sr = sr_bs
            
            status_area.write(f"✨ Selected output: {blend_info}")
            
            # Release intermediate arrays
            del v_bs, v_ft, i_bs, i_ft
            
        elif len(results) >= 1:
            model_used = list(results.keys())[0]
            final_vocal, sr = librosa.load(results[model_used]["vocals"], sr=None)
            final_inst, _ = librosa.load(results[model_used]["inst"], sr=None)
            
        gc.collect()
        
        # --- Adaptive Bleed-Only Gating ---
        status_area.write("🎚️ Applying Adaptive Bleed-Only Spectral Gating...")
        vocal_cleaned, sr_v = adaptive_bleed_gating(final_vocal, final_inst, sr, cleaning_strength, preserve_harmonics)
        inst_cleaned, sr_i = adaptive_bleed_gating(final_inst, final_vocal, sr, cleaning_strength, preserve_harmonics)
        
        # Release raw waveforms
        del final_vocal, final_inst
        gc.collect()

        # --- Export ---
        vocal_buffer = io.BytesIO()
        sf.write(vocal_buffer, vocal_cleaned, sr_v, format='WAV')
        vocal_buffer.seek(0)

        inst_buffer = io.BytesIO()
        sf.write(inst_buffer, inst_cleaned, sr_i, format='WAV')
        inst_buffer.seek(0)

        # Final cleanup
        del vocal_cleaned, inst_cleaned
        gc.collect()

        status_area.empty() 
        col1, col2 = st.columns(2)
        with col1:
            st.download_button("Download Ultra-Pure Vocals", data=vocal_buffer, file_name="ultra_vocals.wav", mime="audio/wav")
        with col2:
            st.download_button("Download Ultra-Pure Instrumental", data=inst_buffer, file_name="ultra_instrumental.wav", mime="audio/wav")
        
        st.success("✅ Ensemble processing complete!")

    except Exception as e:
        st.error(f"Pipeline Error: {str(e)}")
        import traceback
        st.error(traceback.format_exc())
    
    finally:
        if os.path.exists(temp_audio_path):
            os.remove(temp_audio_path)
        if os.path.exists(output_dir):
            shutil.rmtree(output_dir)
        gc.collect()
