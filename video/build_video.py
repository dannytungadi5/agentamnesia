"""Usage: python build_video.py seg1.wav ... seg6.wav  -> demo.mp4 (each slide lasts its narration + 0.8s)."""
import subprocess, sys, json
wavs = sys.argv[1:]
parts = []
for i, w in enumerate(wavs, 1):
    dur = float(subprocess.check_output(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",w]).decode()) + 0.8
    out = f"seg{i}.mp4"
    subprocess.check_call(["ffmpeg","-y","-loglevel","error","-loop","1","-i",f"slide{i}.png","-i",w,"-t",f"{dur:.2f}",
        "-af","apad","-c:v","libx264","-pix_fmt","yuv420p","-r","24","-c:a","aac","-ar","44100","-ac","1","-shortest",out])
    parts.append(out)
open("list.txt","w").write("".join(f"file '{p}'\n" for p in parts))
subprocess.check_call(["ffmpeg","-y","-loglevel","error","-f","concat","-safe","0","-i","list.txt","-c","copy","demo.mp4"])
print(subprocess.check_output(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0","demo.mp4"]).decode())
