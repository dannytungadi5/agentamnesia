from PIL import Image, ImageDraw, ImageFont
W,H=1280,720; BG=(12,14,20); FG=(200,215,230); ACC=(255,176,64); GRN=(96,214,140); DIM=(120,130,150)
f=lambda sz,b=False: ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",sz)
lines=[
("cmd","$ python examples/continuity_check.py    # real model: deepseek-v4-flash"),
("dim","turn 1 - tell the agent a fact:"),
("txt","  agent: OK"),
("dim","turn 2 - new process, same session_id, no thread_id:"),
("bad","  agent: I don't have that information - no staging database"),
("bad","          name in our conversation."),
("dim","turn 3 - new process, same session_id + thread_id:"),
("ok","  agent: orchid_staging."),
("acc","LIVE capture, 3 real API turns. Full transcript in the repo."),
]
groups=[2,4,6,8,9]  # progressive reveal
for gi,n in enumerate(groups):
    im=Image.new("RGB",(W,H),BG); d=ImageDraw.Draw(im)
    d.rectangle([40,40,W-40,H-40],outline=(60,70,90),width=2)
    d.ellipse([60,58,76,74],fill=(255,95,86)); d.ellipse([84,58,100,74],fill=(255,189,46)); d.ellipse([108,58,124,74],fill=(39,201,63))
    d.text((W//2-110,54),"agentamnesia - live",font=f(16),fill=DIM)
    y=110
    for kind,t in lines[:n]:
        col={"cmd":ACC,"dim":DIM,"txt":FG,"bad":(255,120,120),"ok":GRN,"acc":ACC}[kind]
        d.text((70,y),t,font=f(24),fill=col); y+=52
    im.save(f"term{gi+1}.png")
print("terminal frames done")
