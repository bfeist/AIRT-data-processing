"""Scale Irwin's Station 8 position against paired rover hubs in AS15-82-11062."""
import json
import numpy as np

from panorama import film, world, separation
from exposure_catalog import EVIDENCE, SURFACE, table

# Measured in the 1024 edition (x right and y down).
HUBS = np.array([[137.,830.], [696.,720.]])
REAR = np.array([[606.,774.]])


def rays(data, number, points):
    key="AS15-82-"+str(number)
    grid=np.array(data["grids"][key]["affine"])
    xy=film(grid,(points+.5)*(4000/1024)-.5)
    return world(data["directions"][key]["pose"],xy)*[1,1,-1]


def solve(uv, anchor, width):
    # Intersect the two rays with a common horizontal hub plane.
    q=uv/-uv[:,1:2]
    q*=(90*.0254)/np.linalg.norm(q[1]-q[0])
    forward=(q[1]-q[0])/(90*.0254)
    side=np.cross(forward,[0.,1.,0.])
    mid=q.mean(axis=0)
    centre=mid+np.sign(np.dot(mid,side))*side*width/2
    return anchor-centre[[0,2]], -mid[1]


def fit():
    data=json.loads((EVIDENCE/"directions.json").read_bytes())
    row,= [r for r in table(SURFACE/"rover.tsv") if r["eva"]=="3" and r["id"]=="6"]
    anchor=np.array([float(row["x_m"]), float(row["z_m"])])
    uv=rays(data,11062,HUBS)
    check=rays(data,11061,REAR)
    xy,height=solve(uv,anchor,72*.0254)
    rng=np.random.default_rng(15)
    tests=[]
    for _ in range(500):
        perturbed=rays(data,11062,HUBS+rng.uniform(-6,6,HUBS.shape))
        # Range of plausible lateral offsets, not a measured track width.
        tests.append(solve(perturbed,anchor,rng.uniform(1.5,1.83))[0])
    return dict(shot="AS15-82-11062",anchor=anchor.tolist(),xy=xy.round(3).tolist(),
                above_hub_m=round(float(height),3),
                pixel_width_sensitivity_m=np.percentile(np.linalg.norm(tests-xy,axis=1),[50,95]).round(3).tolist(),
                rear_check_deg=round(float(separation(uv[:1],check)[0]),3))


if __name__=="__main__":
    result=fit()
    print(result)
    (EVIDENCE/"rover_fix.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf8",newline="\n")
