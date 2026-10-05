#!/usr/bin/env python3
"""Render a short, narrated Voice Relay explainer as MP4.
Uses Pillow for vector-style frame art and ffmpeg for H.264/AAC muxing.
"""
from __future__ import annotations
import math, os, subprocess, sys, textwrap
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
AUDIO = ROOT / "voice-relay-explainer-narration.mp3"
OUT = ROOT / "voice-relay-explainer.mp4"
W,H,FPS = 1280,720,24
# Sinch 2026 marketing palette: light Sand canvas, black type, Honey + Ocean,
# plus one semantic accent for success/interruption. Neutrals are supporting.
BG=(250,248,245); GRID=(238,235,230); WHITE=(0,0,0); MUTED=(89,89,89)
# Honey 20 is the brand highlight; deeper honey text preserves AA contrast on Sand.
HONEY=(255,233,122); GOLD=(107,80,0)
CYAN=(24,96,240); BLUE=(24,96,240); CORAL=(239,88,88); GREEN=(5,150,136); VIOLET=(5,150,136)
ASSET_DIR=Path(__file__).resolve().parent / "fonts"

def font(size,bold=False,heading=False):
    name=("Host-Grotesk-Semibold.ttf" if bold else "Host-Grotesk-Regular.ttf") if heading else ("DM-Sans-Bold.ttf" if bold else "DM-Sans-Regular.ttf")
    try: return ImageFont.truetype(str(ASSET_DIR/name),size)
    except OSError: return ImageFont.load_default()
F_TITLE=font(36,True,True); F_HEAD=font(28,True,True); F_BODY=font(24,False,False); F_SMALL=font(22,False,False); F_LABEL=font(20,True,True); F_NUM=font(20,True,False)

narration=(ROOT/"video-narration.txt").read_text().strip()
paragraphs=[p.strip() for p in narration.split("\n\n") if p.strip()]
# Eight visual beats paced against the seven spoken paragraphs: paragraph 2 is
# split into STT and secure-text relay, so each key handoff gets its own picture.
scene_text=[paragraphs[0],
 "First, Sinch listens. Its speech recognition turns the caller’s voice into text.",
 "That text travels over a secure WebSocket to the application.",
 paragraphs[2],paragraphs[3],paragraphs[4],paragraphs[5],paragraphs[6]]
weights=[len(p.split()) for p in scene_text]
probe=subprocess.check_output(["ffprobe","-v","error","-show_entries","format=duration","-of","default=noprint_wrappers=1:nokey=1",str(AUDIO)],text=True)
DUR=float(probe); TOTAL=int(math.ceil(DUR*FPS))
segments=[]; cursor=0.0
for i,w in enumerate(weights):
    end=DUR if i==len(weights)-1 else cursor+DUR*w/sum(weights)
    segments.append((cursor,end)); cursor=end

def smooth(x): return x*x*(3-2*x)
def clamp01(x): return max(0.0,min(1.0,x))
def wrap_words(s, max_chars=58):
    return textwrap.wrap(s,width=max_chars,break_long_words=False,break_on_hyphens=False)
def centered_text(d,xy,s,f,fill,anchor="mm"):
    # Sinch letter-spacing: headings -2%, body -1%; center visually after tracking.
    tracking=-0.02*f.size if f in (F_TITLE,F_HEAD,F_LABEL) else -0.01*f.size
    widths=[f.getlength(ch) for ch in s]
    total=sum(widths)+tracking*max(0,len(s)-1)
    x=xy[0]-total/2
    for ch,w in zip(s,widths):
        d.text((x,xy[1]),ch,font=f,fill=fill,anchor="mm")
        x+=w+tracking

def left_text(d,xy,s,f,fill,tracking=None):
    # left-aligned text with Sinch's tight tracking, used for headers and captions
    if tracking is None: tracking=-0.02*f.size if f in (F_TITLE,F_HEAD,F_LABEL) else -0.01*f.size
    x=xy[0]
    for ch in s:
        d.text((x,xy[1]),ch,font=f,fill=fill,anchor="lt")
        x+=f.getlength(ch)+tracking
def line(d,pts,color,width=3): d.line(pts,fill=color,width=width,joint="curve")
def circle(d,xy,r,outline,fill=None,width=3):
    x,y=xy; d.ellipse((x-r,y-r,x+r,y+r),outline=outline,fill=fill,width=width)
def roundrect(d,box,r,outline,fill=None,width=3): d.rounded_rectangle(box,radius=r,outline=outline,fill=fill,width=width)
def label(d,xy,s,color=WHITE): d.text(xy,s,font=F_LABEL,fill=color,anchor="mm")
def draw_grid(d,t):
    # faint technical graph paper, drifting almost imperceptibly
    ofs=int((t*5)%48)
    for x in range(-48+ofs,W,48): d.line((x,0,x,H),fill=GRID,width=1)
    for y in range(-48+ofs,H,48): d.line((0,y,W,y),fill=GRID,width=1)
    d.rectangle((28,25,W-28,H-25),outline=(224,224,224),width=1)
def header(d,idx,title,tag):
    left_text(d,(62,50),"VOICE RELAY   /   A CALL, EXPLAINED",F_SMALL,GOLD,tracking=0.07*F_SMALL.size)
    left_text(d,(62,88),title,F_TITLE,WHITE)
    d.text((W-64,62),f"{idx+1:02d}   {tag.upper()}",font=F_SMALL,fill=MUTED,anchor="ra")
def caption(d,text):
    # Lower third: restrained transcript card, ample margin and short line lengths
    box=(62,H-156,W-62,H-45)
    d.rounded_rectangle(box,radius=14,fill=(245,240,234),outline=(224,224,224),width=1)
    lines=wrap_words(text,90)
    if len(lines)>3: lines=lines[:3]
    y=box[1]+15
    for s in lines:
        d.text((box[0]+20,y),s,font=F_SMALL,fill=WHITE)
        y+=26

def waveform(d,x1,y,x2,amp,color,t,phase=0):
    pts=[]
    n=max(50,int((x2-x1)/5))
    for i in range(n+1):
        x=x1+(x2-x1)*i/n
        env=0.35+0.65*abs(math.sin(i/n*math.pi*2.3+phase))
        yy=y+math.sin((x-x1)*.055+t*5+phase)*amp*env
        pts.append((int(x),int(yy)))
    line(d,pts,color,3)

def packet(d,x,y,text,color,alpha=1):
    roundrect(d,(x-58,y-22,x+58,y+22),8,color,fill=(255,255,255),width=2)
    centered_text(d,(x,y),text,F_SMALL,color)

def node(d,x,y,r,color,title,sub=None):
    circle(d,(x,y),r,color,fill=(255,255,255),width=3)
    centered_text(d,(x,y-2),title,F_LABEL,color)
    if sub: centered_text(d,(x,y+r+20),sub,F_SMALL,MUTED)
def arrow(d,a,b,color,width=3,head=12):
    line(d,[a,b],color,width)
    ang=math.atan2(b[1]-a[1],b[0]-a[0])
    for delta in (2.55,-2.55):
        p=(b[0]+head*math.cos(ang+delta),b[1]+head*math.sin(ang+delta))
        line(d,[b,p],color,width)

def phone_icon(d,x,y,color):
    roundrect(d,(x-25,y-50,x+25,y+50),12,color,fill=(255,255,255),width=3)
    d.line((x-12,y+35,x+12,y+35),fill=color,width=3)
    circle(d,(x,y-35),3,color,fill=color,width=1)
def speaker(d,x,y,color):
    d.polygon([(x-34,y-18),(x-14,y-18),(x+8,y-38),(x+8,y+38),(x-14,y+18),(x-34,y+18)],outline=color,fill=(255,255,255))
    for r in (22,38,54):
        d.arc((x-5-r,y-r,x-5+r,y+r),-55,55,fill=color,width=3)
def lock_icon(d,x,y,color):
    roundrect(d,(x-17,y-1,x+17,y+26),6,color,fill=(255,255,255),width=3)
    d.arc((x-12,y-18,x+12,y+8),180,360,fill=color,width=3)
    circle(d,(x,y+10),3,color,fill=color,width=1)

def scene0(d,t,p):
    header(d,0,"A phone call starts as sound","The setup")
    phone_icon(d,205,320,GOLD); label(d,(205,400),"CALLER",GOLD)
    waveform(d,250,320,510,56,GOLD,t)
    label(d,(380,242),"RAW AUDIO",GOLD)
    node(d,620,320,88,CYAN,"SINCH","voice edge")
    arrow(d,(512,320),(526,320),GOLD)
    # Raw sound ends at Sinch. Its STT creates words; only those cross the relay.
    arrow(d,(710,320),(807,320),CYAN,3)
    d.line((810,275,810,365),fill=CORAL,width=4)
    node(d,1024,320,86,VIOLET,"AI","text only")
    label(d,(810,230),"AUDIO ENDS HERE",CORAL)
    label(d,(915,385),"TEXT crosses to the application",MUTED)
    caption(d,p)

def scene1(d,t,p):
    header(d,1,"Sinch turns speech into text","STT")
    phone_icon(d,170,305,GOLD); label(d,(170,384),"SPEECH",GOLD)
    waveform(d,215,305,430,43,GOLD,t)
    # transcription lens
    d.polygon([(460,245),(580,305),(460,365)],outline=CYAN,fill=(255,255,255))
    label(d,(502,305),"STT",CYAN)
    arrow(d,(580,305),(700,305),CYAN)
    roundrect(d,(720,242,1100,366),12,CYAN,fill=(255,255,255),width=3)
    centered_text(d,(910,286),"“Can you hear me?”",F_HEAD,WHITE)
    centered_text(d,(910,330),"audio  →  words",F_SMALL,CYAN)
    for i in range(7):
        x=620+(i*31)+(t*90%35)
        circle(d,(int(x),int(305+math.sin(i+t*2)*13)),3,CYAN,fill=CYAN,width=1)
    caption(d,p)

def scene2(d,t,p):
    header(d,2,"Across the relay: plain text","Secure WebSocket")
    roundrect(d,(100,220,370,425),18,CYAN,fill=(255,255,255),width=3)
    centered_text(d,(235,280),"APPLICATION",F_LABEL,WHITE)
    centered_text(d,(235,325),"your logic",F_SMALL,MUTED)
    lock_icon(d,235,380,CYAN)
    # tunnel lanes
    line(d,[(390,260),(880,260)],(196,196,196),3); line(d,[(390,390),(880,390)],(196,196,196),3)
    for j in range(4):
        x=440+((t*130+j*130)%440)
        packet(d,x,325,"text",CYAN)
    label(d,(620,225),"WSS · ENCRYPTED",CYAN)
    roundrect(d,(900,220,1170,425),18,GOLD,fill=(255,255,255),width=3)
    centered_text(d,(1035,280),"SINCH",F_LABEL,WHITE)
    centered_text(d,(1035,325),"STT + TTS",F_SMALL,MUTED)
    left_text(d,(455,447),"No waveforms cross this connection.",F_BODY,WHITE)
    caption(d,p)

def scene3(d,t,p):
    header(d,3,"The model works with words","LLM")
    packet(d,245,320,"question",CYAN)
    arrow(d,(320,320),(440,320),CYAN)
    # Brain-like network drawn as clean graph, not an image.
    pts=[(530,265),(590,225),(650,275),(570,325),(640,365),(710,235),(735,315),(690,385),(800,260),(820,350)]
    edges=[(0,1),(0,3),(1,2),(1,5),(2,3),(2,5),(2,6),(3,4),(3,6),(4,6),(4,7),(5,8),(5,6),(6,8),(6,9),(7,9),(8,9)]
    for a,b in edges: line(d,[pts[a],pts[b]],(196,196,196),2)
    for i,(x,y) in enumerate(pts):
        color=[CYAN,BLUE,GOLD,VIOLET][(i+int(t*2))%4]
        circle(d,(x,y),8+int(2*math.sin(t*3+i)),color,fill=(255,255,255),width=3)
    label(d,(675,435),"LANGUAGE MODEL",GOLD)
    arrow(d,(850,320),(955,320),GOLD)
    packet(d,1055,320,"reply",GOLD)
    left_text(d,(400,482),"Conversation context in. Useful words out.",F_BODY,WHITE)
    caption(d,p)

def scene4(d,t,p):
    header(d,4,"Sinch gives the reply a voice","TTS · Emma")
    packet(d,250,315,"reply text",GOLD)
    arrow(d,(325,315),(470,315),GOLD)
    node(d,585,315,75,CYAN,"TTS","speech synthesis")
    arrow(d,(660,315),(790,315),CYAN)
    speaker(d,860,315,VIOLET)
    waveform(d,920,315,1080,42,VIOLET,t,1.1)
    phone_icon(d,1150,315,VIOLET)
    label(d,(860,405),"EMMA SPEAKS",VIOLET)
    left_text(d,(430,465),"Text becomes speech. Sinch handles the voice.",F_BODY,WHITE)
    caption(d,p)

def scene5(d,t,p):
    header(d,5,"Barge-in: the caller interrupts","Turn-taking")
    a,b=segments[5]
    q=clamp01((t-a)/(b-a))
    speaker(d,260,325,VIOLET)
    # Emma is speaking first; then the caller's interruption cuts the audio;
    # finally the caller's new words start the next turn.
    play_end=725 if q<0.34 else int(725-405*smooth(clamp01((q-0.34)/0.12)))
    if play_end>322:
        waveform(d,320,325,play_end,54*(1 if q<0.34 else max(.08,1-(q-.34)*3)),VIOLET,t,0.5)
    if q<0.34:
        label(d,(505,240),"EMMA IS SPEAKING",VIOLET)
        speaker(d,260,325,VIOLET)
    elif q<0.66:
        label(d,(505,240),"CALLER INTERRUPTS",CORAL)
        phone_icon(d,1010,325,CORAL)
        waveform(d,770,325,960,30,CORAL,t,2.4)
        arrow(d,(760,275),(700,275),CORAL,4)
        d.line((735,257,735,350),fill=CORAL,width=5)
        roundrect(d,(500,420,850,474),10,CORAL,fill=(253,235,235),width=2)
        centered_text(d,(675,447),"interrupt → stop current speech",F_SMALL,CORAL)
    else:
        label(d,(505,240),"NEW TURN",CYAN)
        phone_icon(d,1010,325,CORAL)
        waveform(d,900,325,960,24,CORAL,t,2.4)
        packet(d,770,325,"new words",CYAN)
        arrow(d,(895,325),(835,325),CYAN,4)
        roundrect(d,(875,420,1115,474),10,CYAN,fill=(255,255,255),width=2)
        centered_text(d,(995,447),"new words → next turn",F_SMALL,CYAN)
    caption(d,p)

def scene6(d,t,p):
    header(d,6,"Voice Relay keeps the app text-first","The division of labor")
    # audio in at left; text pathway through app; audio out on right
    phone_icon(d,112,315,GOLD); label(d,(112,395),"CALLER",GOLD)
    waveform(d,160,315,300,34,GOLD,t)
    node(d,355,315,50,CYAN,"STT")
    packet(d,485,315,"words",CYAN)
    arrow(d,(405,315),(425,315),CYAN)
    arrow(d,(545,315),(610,315),CYAN)
    node(d,705,315,73,BLUE,"APP","LLM / logic")
    arrow(d,(780,315),(845,315),GOLD)
    packet(d,900,315,"reply",GOLD)
    arrow(d,(958,315),(995,315),GOLD)
    node(d,1045,315,50,VIOLET,"TTS")
    waveform(d,1095,315,1160,34,VIOLET,t,1.4)
    left_text(d,(330,430),"Streams is the sibling for teams bringing their own speech stack.",F_BODY,WHITE)
    caption(d,p)

def scene7(d,t,p):
    header(d,7,"One call. Two directions.","Voice Relay")
    # Final complete pipeline, with text line glowing through the middle.
    xs=[110,285,465,650,835,1010,1170]
    titles=["CALLER","SINCH\nSTT","TEXT","APP\nLLM","TEXT","SINCH\nTTS","EMMA"]
    colors=[GOLD,CYAN,CYAN,BLUE,GOLD,VIOLET,VIOLET]
    for i,(x,title,c) in enumerate(zip(xs,titles,colors)):
        circle(d,(x,310),48,c,fill=(255,255,255),width=3)
        for j,part in enumerate(title.split("\n")):
            centered_text(d,(x,300+j*24),part,F_SMALL if len(part)>6 else F_LABEL,c)
        if i<len(xs)-1:
            arrow(d,(x+52,310),(xs[i+1]-52,310),colors[min(i+1,len(colors)-1)],3)
    # packets travel over both text links
    for offset in (0,0.5):
        x=465+((t*100+offset*185)%370)
        packet(d,x,220,"plain text",CYAN)
    left_text(d,(310,435),"Speech at the edge. Intelligence in the middle.",F_HEAD,WHITE)
    left_text(d,(385,485),"And the relay between them? Plain text.",F_BODY,GOLD)
    caption(d,p)

DRAW=[scene0,scene1,scene2,scene3,scene4,scene5,scene6,scene7]
TAGS=["call begins","speech to text","secure relay","language model","text to speech","interruptions","product design","closing"]

def frame_at(t):
    idx=len(segments)-1
    for i,(a,b) in enumerate(segments):
        if a<=t<b: idx=i; break
    a,b=segments[idx]
    local=(t-a)/max(.01,b-a)
    # 2x working resolution for clean, handwritten-feeling vector lines
    im=Image.new("RGB",(W,H),BG); d=ImageDraw.Draw(im)
    draw_grid(d,t)
    DRAW[idx](d,t,scene_text[idx])
    # hand-drawn echo strokes on main perimeter, very subtle
    # progress bar shows the narrated sequence advancing
    prog=clamp01(t/DUR)
    d.rounded_rectangle((62,H-29,W-62,H-22),radius=3,fill=(224,224,224))
    d.rounded_rectangle((62,H-29,62+int((W-124)*prog),H-22),radius=3,fill=HONEY)
    d.text((W-64,H-54),f"{int(t//60):02d}:{int(t%60):02d}",font=F_SMALL,fill=MUTED,anchor="ra")
    return im

cmd=["ffmpeg","-hide_banner","-loglevel","error","-y",
     "-f","rawvideo","-pix_fmt","rgb24","-s:v",f"{W}x{H}","-r",str(FPS),"-i","-",
     "-i",str(AUDIO),"-t",f"{DUR:.3f}","-c:v","libx264","-preset","medium","-crf","20",
     "-pix_fmt","yuv420p","-c:a","aac","-b:a","192k","-movflags","+faststart",str(OUT)]
p=subprocess.Popen(cmd,stdin=subprocess.PIPE)
try:
    for n in range(TOTAL):
        t=n/FPS
        im=frame_at(t)
        p.stdin.write(im.tobytes())
        if n%240==0: print(f"rendered {n}/{TOTAL} frames",flush=True)
    p.stdin.close()
    rc=p.wait()
except BrokenPipeError:
    rc=p.wait()
    raise SystemExit(f"ffmpeg pipe closed (exit {rc})")
if rc:
    raise SystemExit(f"ffmpeg failed with exit {rc}")
print(f"wrote {OUT} ({TOTAL} frames, {DUR:.2f}s)")
