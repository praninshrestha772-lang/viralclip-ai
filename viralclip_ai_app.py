import streamlit as st
import os, tempfile, re, random, uuid
from moviepy.editor import *
import openai

st.set_page_config(page_title="ViralClip AI", page_icon="🎬", layout="wide")
st.title("🎬 ViralClip AI - FULL VERSION")
st.markdown("AI Viral Video Generator 🚀")

# --- API KEY ---
if "client" not in st.session_state:
    api_key = st.text_input("Enter OpenAI API Key", type="password")
    if api_key:
        st.session_state.client = openai.OpenAI(api_key=api_key)
    else:
        st.stop()
client = st.session_state.client

# --- UI ---
mode = st.selectbox("Mode", ["Funny 😂", "Hype 🔥", "Meme 🤡"])
dub_language = st.selectbox("🌍 Auto Dub", ["None", "Hindi", "Nepali", "English"])
video_file = st.file_uploader("Upload Video", type=["mp4"])
music_files = st.file_uploader("Upload Music (optional)", type=["mp3"], accept_multiple_files=True)

# --- FUNCTIONS ---

def generate_voice(text):
    path = f"voice_{uuid.uuid4()}.mp3"
    response = client.audio.speech.create(
        model="gpt-4o-mini-tts",
        voice="alloy",
        input=text[:1000]
    )
    with open(path, "wb") as f:
        f.write(response.read())
    return path

def create_subtitles(subclip, segments):
    subs = []
    for seg in segments:
        txt = TextClip(
            seg["text"],
            fontsize=45,
            color="white",
            stroke_color="black",
            stroke_width=3,
            method="caption",
            size=(subclip.w * 0.9, None),
            align="center"
        )
        txt = txt.set_start(seg["start"]).set_duration(seg["end"] - seg["start"])
        txt = txt.set_position(lambda t: ('center', subclip.h - 120 - 20*(1-t)))
        txt = txt.crossfadein(0.2)
        txt = txt.fx(vfx.resize, lambda t: 1 + 0.1*abs((t*2-1)))
        subs.append(txt)
    return subs

# --- MAIN ---
if video_file:

    if video_file.size > 50 * 1024 * 1024:
        st.error("Max 50MB video")
        st.stop()

    with tempfile.NamedTemporaryFile(delete=False, suffix=".mp4") as tmp:
        tmp.write(video_file.read())
        video_path = tmp.name

    video = VideoFileClip(video_path).resize(height=720)
    st.video(video_file)

    if st.button("🚀 Generate Viral Clips"):

        # --- TRANSCRIBE ---
        with st.spinner("Transcribing..."):
            audio_path = video_path.replace(".mp4", ".mp3")
            video.audio.write_audiofile(audio_path)

            with open(audio_path, "rb") as f:
                transcription = client.audio.transcriptions.create(
                    model="whisper-1",
                    file=f,
                    response_format="verbose_json"
                )

        segments = transcription.segments
        transcript = transcription.text

        # --- TRANSLATE (DUB) ---
        if dub_language != "None":
            translated = client.chat.completions.create(
                model="gpt-4o",
                messages=[{
                    "role": "user",
                    "content": f"Translate to {dub_language}: {transcript}"
                }]
            ).choices[0].message.content
        else:
            translated = None

        # --- GPT CLIP DETECTION ---
        response = client.chat.completions.create(
            model="gpt-4o",
            messages=[{
                "role": "user",
                "content": f'''
                Find 2 viral moments.
                Transcript: {transcript}

                Format:
                Clip 1
                Time: 10-30
                Title: ...
                Caption: ...
                '''
            }]
        )

        gpt_output = response.choices[0].message.content

        # --- PARSE ---
        clips = []
        current = {}
        for line in gpt_output.splitlines():
            line = line.strip()
            if not line: continue
            if line.startswith("Clip"):
                if current: clips.append(current)
                current = {}
            elif "Time:" in line:
                t = re.findall(r"\d+", line)
                if len(t)==2:
                    current["start"], current["end"] = int(t[0]), int(t[1])
            elif "Title:" in line:
                current["title"] = line.split(":",1)[1]
            elif "Caption:" in line:
                current["caption"] = line.split(":",1)[1]
        if current: clips.append(current)

        # --- GENERATE ---
        output_folder="clips"
        os.makedirs(output_folder,exist_ok=True)

        progress=st.progress(0)

        for i, c in enumerate(clips):
            try:
                start = c.get("start",0)
                end = min(video.duration, start+20)

                subclip = video.subclip(start,end)

                # --- SUBTITLES ---
                clip_segments = [s for s in segments if start <= s["start"] <= end]
                subs = create_subtitles(subclip, clip_segments)

                # --- CAPTIONS ---
                words = c.get("caption","").split()
                word_clips=[]
                for j, word in enumerate(words):
                    txt = TextClip(
                        word,
                        fontsize=40,
                        color=random.choice(["yellow","cyan","white"]),
                        stroke_color="black",
                        stroke_width=2,
                        method="caption"
                    ).set_duration(0.5)

                    txt = txt.set_position(('center', subclip.h-80))
                    txt = txt.set_start(j*0.5)
                    word_clips.append(txt)

                overlay = CompositeVideoClip(subs + word_clips, size=(subclip.w, subclip.h))
                final = CompositeVideoClip([subclip, overlay])

                # --- DUB ---
                if translated:
                    voice_path = generate_voice(translated)
                    voice_clip = AudioFileClip(voice_path).subclip(0, subclip.duration)
                    final = final.set_audio(voice_clip)
                else:
                    final = final.set_audio(subclip.audio)

                # --- MUSIC ---
                if music_files:
                    music = random.choice(music_files)
                    music_clip = AudioFileClip(music.name).subclip(0, subclip.duration).volumex(0.3)
                    final = final.set_audio(music_clip)

                # --- SAVE ---
                out = f"{output_folder}/clip_{i+1}.mp4"
                final.write_videofile(out, codec="libx264", audio_codec="aac", verbose=False, logger=None)

                st.success(f"Clip {i+1}")
                st.video(out)

                with open(out,"rb") as f:
                    st.download_button(f"Download {i+1}", f)

                subclip.close()
                final.close()

            except Exception as e:
                st.error(e)

            progress.progress((i+1)/len(clips))

        st.success("🎉 Done!")

    try:
        os.unlink(video_path)
        os.unlink(audio_path)
    except:
        pass
