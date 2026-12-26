"""Run from the zpace asset directory with the Hana module on sys.path."""
import math
import random
import tre as be

be.setGPU("discrete")
be.setFPS(60)
be.start(1000,1000,"zpace")
be.windowResizable(False)
be.windowColor((20,0,20))
be.setRenderDepth(100000)
be.setMouseCap(True)
be.defaults.smooth(False)
cam=be.camera
cam.fov(40)
cam.yaw(330)
be.lighting.direction(-1,.3,0)
be.lighting.intensity(1.8)
be.lighting.ambient(.03)
be.lighting.indirect(0)
be.lighting.specular(0)

images=[("space_craft.png",(-25,-25),(1050,1050)),
        ("control1.png",(35,675),(500,500)),
        ("control2.png",(490,675),(500,500)),
        ("cursor.png",(0,0),(50,50))]
pending=[be.loadAsync("image",name,pos=pos,size=size) for name,pos,size in images]
font=be.loadFont("Himort.ttf",64)
vel=be.loadText("0",font)
tot_vel=be.loadHud(vel,(460,40))
tot_vel.color((50,250,50))
prompt=be.loadHud(be.loadText("PRESS P TO START PILOTING",font),(25,500))
prompt.color((50,250,50))
prompt.layer("overlay")
ship,control1,control2,cursor=(job.result() for job in pending)
cursor.layer("overlay")
parts=(ship,control1,control2,tot_vel)
for h in parts:
    h.layer("hud")
cockpit=be.hudGroup(parts)
stars=be.createParticles("square",count=312,mode="2D",size=(5,5),seed=72)
stars.wrap()
stars.pause()
rocks=[]
for i in range(1,4):
    mesh=be.loadModel("",f"rock{i}.png",transparent=True)
    mesh.billboard("camera")
    mesh.alphaMode("cutout",.5)
    mesh.layer("world")
    mesh.renderDistance(320)
    mesh.shadowDistance(25)
    rocks.append(mesh)
sun=be.loadModel("","sun.png",scale=2000,transparent=True,lit=False,castShadow=False)
sun.billboard("camera")
zerp=be.loadModel("sphere","zerp_planet.png",(75,75,-10000),5000,(0,350,350))
azur=be.loadModel("sphere","azur.png",(50000,100,-12000),8000,(0,5,10))

piloting=False
speed=vx=vy=roll=0.
shown=0


def place(rock, distance):
    direction=-1 if speed<0 else 1
    rock.pos(cam.point(direction*distance,random.uniform(-35,35),random.uniform(-35,35)))
    # A billboard preserves local roll while it follows the camera.
    rock.rotation(0,0,random.uniform(0,360))
    return random.uniform(.1,10)


field=[]
for _ in range(20):
    rock=random.choice(rocks).clone()
    field.append([rock,place(rock,random.uniform(100,300))])


def steer(dt, mx, my):
    global vx,vy,roll,speed
    k=1-.95**(dt*60)
    dx,dy=(500-mx)*.015,(500-my)*.015
    if abs(dx)<.5 and abs(dy)<.5:
        dx=dy=0
    vx=be.lerp(vx,dx,k)
    vy=be.lerp(vy,-dy,k)
    roll=be.lerp(roll,(be.keyDown("a")-be.keyDown("d"))*.01,k)
    speed=max(-50,min(100,speed+10*(be.keyDown("w")-be.keyDown("s"))*dt))
    angular=cam.fov()*.06*dt
    cam.rotate(-vx*angular,vy*angular,-math.degrees(roll)*60*dt,free=True)
    cam.move(z=-speed,perSecond=True)
    stars.velocity(60*vx,-60*vy)
    stars.angularVelocity(math.degrees(roll)*60)
    control1.pos(35-dx,675+dy)
    control2.pos(490,675-speed)


def update_rocks(center):
    global speed
    forward=cam.forward()
    direction=(speed>=1)-(speed<=-1)
    for entry in field:
        rock,size=entry
        pos=rock.pos()
        dist=math.dist(pos,center)
        hit=dist<size*.5+8
        if hit:
            speed=math.copysign(max(0,abs(speed)-20),speed)
            cockpit.shake(intensity=20,duration=.5,decay=True)
        along=sum((p-c)*f for p,c,f in zip(pos,center,forward))
        if hit or dist>320 or along*direction < -20:
            entry[1]=size=place(rock,random.uniform(220,310))
            dist=cam.distanceTo(rock)
        rock.scale(size*max(.01,min(1,(320-dist)/100)))
        rock.render()


be.setMaterialSorting(True)
while be.running() and not be.keyDown("escape"):
    dt=be.deltaTime()
    mx,my=be.mousePosXY()
    if be.keyPressed("p"):
        piloting=not piloting
        stars.pause(not piloting)
    if piloting:
        steer(dt,mx,my)
    center=cam.pos()
    x,y,z=center
    sun.pos(x-15000,y+5000,z-20000)
    zerp.rotate(0,.6*dt,0)
    azur.rotate(0,-.6*dt,0)
    stars.render()
    zerp.render()
    azur.render()
    sun.render()
    update_rocks(center)
    if shown!=int(speed):
        shown=int(speed)
        vel.text(str(shown))
    cockpit.render()
    if not piloting:
        prompt.render()
    cursor.pos(mx-25,my-25)
    cursor.rotation((math.degrees(math.atan2(500-mx,500-my))+315)%360)
    cursor.render()
    be.flip()

be.quit()
