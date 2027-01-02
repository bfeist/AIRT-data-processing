import cv2
import numpy as np
from spur_cloud import DEST, gpu, model_for
from fastgs_visit import draw
import av

TARGET=np.array([-.84,-3.14,-.18])
HOME=np.array([.05,.72,.24])


def virtual(eye, w=1100, h=660):
    forward=TARGET-eye
    forward/=np.linalg.norm(forward)
    right=np.cross(forward,[0.,0.,1.])
    right/=np.linalg.norm(right)
    r=np.stack([right,np.cross(forward,right),forward])
    mat=np.eye(4)
    mat[:3]=np.c_[r,-r@eye]
    focal=w*.62
    return gpu(mat),gpu(eye),w,h,focal,focal,w/2,h/2


def main():
    with np.load(DEST/"cloud.npz") as data:
        o=data["observations"]
        rgb=data["rgb"]
    model=model_for(o[:,:3],rgb,o[:,6])
    for name,eye in [("start",HOME),("left",np.array([.75,.45,.6])),("right",np.array([-.75,.45,.6]))]:
        image=draw(model,virtual(eye))
        cv2.imwrite(str(DEST/(name+".jpg")), image[...,::-1],[cv2.IMWRITE_JPEG_QUALITY,95])
    with av.open(str(DEST/"Spur.mp4"),"w") as movie:
        stream=movie.add_stream("libx264",rate=30)
        stream.width,stream.height,stream.pix_fmt=1280,768,"yuv420p"
        stream.options={"crf":"16","preset":"fast"}
        for t in np.linspace(0,2*np.pi,300,endpoint=False):
            eye=HOME+np.array([.72*np.sin(t),.18*(np.cos(t)-1),.27*(1-np.cos(t))])
            rgb=draw(model,virtual(eye,1280,768))
            frame=av.VideoFrame.from_ndarray(rgb,format="rgb24")
            for packet in stream.encode(frame):
                movie.mux(packet)
        for packet in stream.encode():
            movie.mux(packet)
    with av.open(str(DEST/"Spur.mp4")) as movie:
        assert sum(1 for _ in movie.decode(video=0))==300


if __name__=="__main__":
    main()
