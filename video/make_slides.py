from PIL import Image, ImageDraw, ImageFont
W,H=1280,720
BG=(18,24,38);FG=(232,236,244);ACC=(255,176,64);OK=(96,214,140);BAD=(255,107,107);DIM=(140,150,170)
F="/usr/share/fonts/truetype/dejavu/"
def f(sz,b=False,m=False):
    return ImageFont.truetype(F+("DejaVuSansMono.ttf" if m else ("DejaVuSans-Bold.ttf" if b else "DejaVuSans.ttf")),sz)
def base(title,sub=None):
    im=Image.new("RGB",(W,H),BG);d=ImageDraw.Draw(im)
    d.rectangle([0,0,12,H],fill=ACC)
    d.text((60,44),title,font=f(40,True),fill=FG)
    if sub:d.text((60,102),sub,font=f(22),fill=DIM)
    d.text((60,H-44),"AgentAmnesia  |  OpenMinion 0.1.24  |  Cortensor Hackathon #5",font=f(16),fill=DIM)
    return im,d
slides=[]
im,d=base("AgentAmnesia","Does your OpenMinion agent actually remember? Measure it.")
for i,t in enumerate(["Deterministic probes: no real model needed","Scored 30-question recall test on a real model","Findings for the Cortensor building-block track"]):
    d.text((90,230+i*70),"> "+t,font=f(30),fill=FG if i else ACC)
slides.append(im)
im,d=base("The problem","The docs call session_id \"session continuity\"")
for i,t in enumerate(["Run 1:  \"The staging database is orchid_staging.\"","Run 2 (new process, same session_id):","        \"What is the staging database named?\"","","Reply:  \"I don't have that information.\""]):
    d.text((90,200+i*62),t,font=f(28,m=True),fill=BAD if "Reply" in t else FG)
slides.append(im)
rows=[("P1","session_id continuity","FAIL"),("P2","same Agent, 2nd run()","FAIL"),("P3","thread_id continuity","PASS"),("P4","CLI --session / --resume","FAIL"),("P5","auto-memory stores user fact","FAIL"),("P6","inbound stored once","PASS"),("P7","seeded memory reaches prompt","PASS"),("P8","expiry + GC (#677, #824)","PASS"),("P9","memctl in standard home","FAIL")]
im,d=base("Deterministic audit","A capture server counts model requests that contain the fact")
for i,(a,b,c) in enumerate(rows):
    y=170+i*50
    d.text((90,y),a,font=f(26,m=True),fill=DIM);d.text((170,y),b,font=f(26,m=True),fill=FG)
    d.text((700,y),c,font=f(26,True,True),fill=OK if c=="PASS" else BAD)
d.text((90,640),"5 pass, 5 fail, 1 info (P8 is two checks). Free, about 1 minute.",font=f(22),fill=ACC)
slides.append(im)
im,d=base("Real model recall","deepseek-v4-flash, 30 questions, each in a fresh process")
hdr=["Route","Facts","Corrected","Traps"]
data=[["session_id only","0/10","0/10","9/10"],["+ thread_id","9/10","0/10","9/10"]]
xs=[90,520,700,900]
for x,h in zip(xs,hdr):d.text((x,200),h,font=f(26,True),fill=ACC)
for r,row in enumerate(data):
    for x,v in zip(xs,row):d.text((x,270+r*70),v,font=f(30,m=True),fill=FG if x==90 else (OK if v in("9/10",) else (BAD if v=="0/10" else FG)))
d.text((90,470),"With thread_id, corrections still return the OLD value (6 of 10;",font=f(24),fill=FG)
d.text((90,505),"the SDK freshness guard refused the other 4).",font=f(24),fill=FG)
d.text((90,570),"Corrections lead: deepseek kept old values; glm-5.3-flash did not. Model-dependent.",font=f(24),fill=ACC)
slides.append(im)
im,d=base("What we learned")
for i,t in enumerate(["1. session_id names a session; it does not continue a thread.","    Pass thread_id (or CLI --resume).","2. Auto-memory stores decisions, not user facts.","3. memctl fails in a standard home layout.","4. Corrections are not picked up (one model, needs more runs).","5. Expiry + GC bugs #677 / #824 are fixed in 0.1.24."]):
    d.text((80,160+i*70),t,font=f(26),fill=FG)
slides.append(im)
im,d=base("Try it","One command, free, MIT licensed")
d.text((90,230),"pip install openminion==0.1.24",font=f(30,m=True),fill=ACC)
d.text((90,290),"python -m memorykeeper.cli audit --out out",font=f(30,m=True),fill=ACC)
d.text((90,420),"Reports: AUDIT_REPORT.md, RECALL_REPORT.md",font=f(26),fill=FG)
d.text((90,470),"Docs: SDK workflow, Building Blocks Tested, What We Learned",font=f(26),fill=FG)
slides.append(im)
for i,s in enumerate(slides):s.save(f"slide{i+1}.png")
