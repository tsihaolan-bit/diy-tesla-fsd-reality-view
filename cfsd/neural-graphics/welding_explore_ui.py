"""Interactive historical viewport and desktop-only window recording."""
import ctypes
from ctypes import wintypes
import time
import tkinter as tk

import cv2
import numpy as np
from PIL import Image,ImageGrab,ImageTk
from welding_compare import encoder

W,H=852,662
LEFT,TOP,SIDE=14,58,504
PRE_X,PRE_Y,SMALL=551,330,209
TRACK_X,TRACK_Y,TRACK_W=25,604,652


def camera(front,yaw,pitch,radius,pan):
    target=front[:3,3]+front[:3,:3]@np.array([pan[0],.20+pan[1],.5+pan[2]])
    eye=target+radius*front[:3,:3]@np.array([np.sin(yaw)*np.cos(pitch),-np.sin(pitch),-np.cos(yaw)*np.cos(pitch)])
    z=target-eye;z/=np.linalg.norm(z)
    x=np.cross(front[:3,1],z);x/=np.linalg.norm(x)
    pose=np.eye(4);pose[:3,3]=eye;pose[:3,:3]=np.column_stack((x,np.cross(z,x),z));return pose


class Window:
    def __init__(self,first,last,offline=False,title="焊装厂"):
        user=self.user=ctypes.windll.user32
        user.SetProcessDPIAware()
        user.GetAncestor.argtypes=[wintypes.HWND,ctypes.c_uint];user.GetAncestor.restype=wintypes.HWND
        user.WindowFromPoint.argtypes=[wintypes.POINT];user.WindowFromPoint.restype=wintypes.HWND
        self.title=title
        self.root=tk.Tk();self.root.title(title+" | 现场与历史地图")
        self.root.geometry(f"{W}x{H}+24+36");self.root.resizable(False,False)
        self.root.attributes("-topmost",True)
        self.c=tk.Canvas(self.root,width=W,height=H,bg="#111920",highlightthickness=0)
        self.c.pack()
        self.first,self.last=first,last
        self.offline=offline
        self.mode="history" if offline else "live"
        self.limit=self.selected=first
        self.dirty=True;self.closed=False;self.drag=None;self.actions=[]
        self.reset_view()
        self.root.protocol("WM_DELETE_WINDOW",self.close)
        self.root.bind("<Escape>",lambda e:self.close())
        self.c.bind("<Button-1>",self.press)
        self.c.bind("<B1-Motion>",self.move)
        self.c.bind("<ButtonRelease-1>",lambda e:setattr(self,"drag",None))
        self.c.bind("<Button-3>",lambda e:self.start_pan(e))
        self.c.bind("<B3-Motion>",self.move)
        self.c.bind("<ButtonRelease-3>",lambda e:setattr(self,"drag",None))
        self.c.bind("<MouseWheel>",self.wheel)
        self.root.update()
        self.hwnd=user.GetAncestor(self.c.winfo_id(),2)
        self.x,self.y=self.c.winfo_rootx(),self.c.winfo_rooty()
        self.imgs=[];self.desktop=None

    def close(self):
        self.closed=True

    def event(self,action):
        self.dirty=True
        self.actions.append(dict(action=action,time=time.perf_counter(),selected=self.selected,
            mode=self.mode,yaw=self.yaw,pitch=self.pitch,radius=self.radius,pan=self.pan.copy()))

    def reset_view(self):
        self.yaw=.15;self.pitch=.38;self.radius=1.9;self.pan=[0.,0.,0.]

    def tx(self,i):
        return TRACK_X+(i-self.first)*TRACK_W/(self.last-self.first)

    def select(self,x):
        self.selected=int(np.clip(round(self.first+(x-TRACK_X)*(self.last-self.first)/TRACK_W),self.first,self.limit))
        self.mode="history";self.event("timeline")

    def press(self,e):
        if abs(e.y-TRACK_Y)<20 and TRACK_X-12<=e.x<=TRACK_X+TRACK_W+12:
            self.drag=("time",e.x,e.y);self.select(e.x)
        elif e.x>=705 and 574<=e.y<=621 and not self.offline:
            self.mode="live";self.drag=None;self.event("live")
        elif self.mode=="history" and LEFT<=e.x<=LEFT+SIDE and TOP<=e.y<=TOP+SIDE:
            self.drag=("orbit",e.x,e.y)

    def start_pan(self,e):
        if self.mode=="history":
            self.drag=("pan",e.x,e.y)

    def move(self,e):
        if not self.drag:return
        kind,x,y=self.drag
        if kind=="time":self.select(e.x)
        if kind=="orbit":
            self.yaw-=(e.x-x)*.008
            self.pitch=float(np.clip(self.pitch+(e.y-y)*.006,-1.42,1.42))
            self.event("orbit")
        if kind=="pan":
            dx=(e.x-x)*self.radius*.003
            self.pan[0]-=dx*np.cos(self.yaw);self.pan[2]-=dx*np.sin(self.yaw)
            self.pan[1]-=(e.y-y)*self.radius*.003;self.event("pan")
        self.drag=(kind,e.x,e.y)

    def wheel(self,e):
        if self.mode=="history":
            self.radius=float(np.clip(self.radius*(.85 if e.delta>0 else 1.18),.4,16))
            self.event("zoom")

    def text(self,x,y,label,size=12,color="#dce8ec",bold=False):
        self.c.create_text(x,y,text=label,anchor="nw",fill=color,
                           font=("Microsoft YaHei UI",size,"bold" if bold else "normal"))

    def picture(self,rgb,x,y,size):
        im=Image.fromarray(rgb).resize((size,size),Image.Resampling.BILINEAR)
        photo=ImageTk.PhotoImage(im);self.imgs.append(photo)
        self.c.create_image(x,y,image=photo,anchor="nw")
        return np.asarray(im)

    def draw(self,main,live,preview,source,rev,points,seq,history_frame=None,verify=True,age_label=None):
        self.c.delete("all");self.imgs=[]
        self.text(14,10,self.title+"  /  "+("实时跟车" if self.mode=="live" else "历史自由视角"),18,bold=True)
        self.text(548,19,age_label or ("探索记录     "+f"{(source-self.first)/10:.1f} s"),12,"#68d9c6")
        main_ref=self.picture(main,LEFT,TOP,SIDE)
        self.text(551,56,("最近收到的车端前视" if age_label else "小车当前画面") if not self.offline else "归档末帧视角",12,bold=True)
        self.picture(live,551,84,SMALL)
        self.text(PRE_X,302,"从磁盘读回的最新地图",12,bold=True)
        ref=self.picture(preview,PRE_X,PRE_Y,SMALL)
        self.text(551,544,f"已发布 {rev} 次观测   ·   {points:,} 点",10)
        self.text(15,567,("当前跟车" if history_frame is None else f"回看 {(history_frame-self.first)/10:.1f} s 位置")
                      +"     拖时间轴回看",11)
        self.c.create_line(TRACK_X,TRACK_Y,TRACK_X+TRACK_W,TRACK_Y,fill="#384950",width=6)
        self.c.create_line(TRACK_X,TRACK_Y,self.tx(self.limit),TRACK_Y,fill="#46ae9d",width=6)
        pos=self.tx(self.limit if self.mode=="live" else self.selected)
        self.c.create_oval(pos-7,TRACK_Y-7,pos+7,TRACK_Y+7,fill="#f3d489",outline="")
        self.text(TRACK_X,623,"0 s",10);self.text(TRACK_X+TRACK_W-32,623,f"{(self.last-self.first)/10:g} s",10)
        if not self.offline:
            self.c.create_rectangle(706,579,835,619,fill="#225a55",outline="#5caf9d")
            self.text(718,585,"返回实时跟车",12)
        if self.mode=="history":
            self.text(135,628,"左拖旋转    右拖平移    滚轮缩放",10,"#b9c9ca")
        token=((seq*61)%251,(seq*107)%251,(seq*181)%251)
        self.c.create_rectangle(W-10,1,W-2,9,fill="#%02x%02x%02x"%token,outline="")
        self.root.update_idletasks()
        if not verify:return None
        self.desktop=None
        self.x,self.y=self.c.winfo_rootx(),self.c.winfo_rooty()
        for _ in range(3):
            if ctypes.windll.dwmapi.DwmFlush()!=0:break
            if not all(self.owns(x,y) for x in (2,W//2,W-3) for y in (2,H//2,H-3)):continue
            snap=ImageGrab.grab(bbox=(self.x,self.y,self.x+W,self.y+H),all_screens=True)
            good=snap.getpixel((W-6,5))==token
            for dx,dy in ((37,53),(107,125),(175,77)):
                good=good and np.abs(np.array(snap.getpixel((PRE_X+dx,PRE_Y+dy)))-ref[dy,dx]).max()<=2
                good=good and np.abs(np.array(snap.getpixel((LEFT+dx,TOP+dy)))-main_ref[dy,dx]).max()<=2
            if good:
                self.desktop=snap
                return time.perf_counter()
        return None

    def owns(self,dx,dy):
        h=self.user.WindowFromPoint(wintypes.POINT(self.x+dx,self.y+dy))
        return self.user.GetAncestor(h,2)==self.hwnd


class Recorder:
    def __init__(self):
        self.frames=[]
        self.skips=0

    def capture(self,seen,desktop):
        if seen is None:
            self.skips+=1
            return
        ok,jpg=cv2.imencode(".jpg",cv2.cvtColor(np.asarray(desktop),cv2.COLOR_RGB2BGR),
                             [cv2.IMWRITE_JPEG_QUALITY,94])
        if not ok:raise RuntimeError("Failed to encode desktop capture")
        self.frames.append((seen,jpg))

    def finish(self,exe,path):
        if not self.frames:raise RuntimeError("No owned desktop frames")
        fps=20;idx=0;last=-1
        count=int((self.frames[-1][0]-self.frames[0][0])*fps)+1
        with encoder(exe,path,W,H,fps) as stream:
            for j in range(count):
                stamp=self.frames[0][0]+j/fps
                while idx+1<len(self.frames) and self.frames[idx+1][0]<=stamp:idx+=1
                if idx!=last:
                    rgb=cv2.cvtColor(cv2.imdecode(self.frames[idx][1],cv2.IMREAD_COLOR),cv2.COLOR_BGR2RGB)
                    payload=rgb.tobytes();last=idx
                stream.write(payload)
        return dict(captures=len(self.frames),frames=count,fps=fps,missed_ownership=self.skips)
