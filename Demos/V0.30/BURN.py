"""Run from the BURN asset directory with the Hana module on sys.path."""
import math
import random
import tre as be

be.setGPU("discrete")
be.setFPS(60)
be.start(1920,1080,"BURN",True)
be.windowIcon("mistletoe.png")
be.windowResizable(False)
be.toggleFullscreen()
be.setMouseCap(True)

be.windowColor((0,0,50))
be.setGravity((0,-5,0))
be.defaults.smooth(False)
be.setMaterialSorting(True)
sounds=("fire","guitar","explosion","win","wind","damage","attack")
loading={name:be.loadAsync("sound",name+".mp3") for name in sounds}

floor=be.loadModel("","floor.png",(0,-1,0),(180,175,0),(90,0,0))
floor.addPhysics("static")

mistletoe=be.loadModel("","mistletoe.png",(0,-1.6,-85),1,(0,0,0),True)

fire=be.loadModel("","fire.png",(2,-0.5,2),-4,(0,0,0),True)
fire.lighting(False)
fire.castShadow(False)
fire.alphaMode("additive")
flames=fire.clone(count=3)
flames.addPhysics("kinematic",sensor=True,size=(1,1,2.4))
sparks=be.createParticles("square",count=100,mode="3D",size=.05,additive=True)
sparks.emission(0)
sparks.lifetime(.34)
sparks.gravity(0,1.7,0)
sparks.spread(.7,.7,.7)
sparks.colorOverLife((255,190,20),(245,35,5))
sparks.opacityOverLife(1,0)
sparks.sizeOverLife(.2)

tree=be.loadModel("","tree.png",(1,-0.4,1),1.3,(0,0,0),True)

toyshop=be.loadModel("","toyshop.png",(0,19,80),40,(0,180,0),True)
toyshop.addPhysics("static")

moon=be.loadModel("","moon.png",(-100,150,100),150,(40,140,0),True)
moon.lighting(False)

ice=be.loadModel("","ice.png",(-10,19,-10),40,(0,0,0),True)

grass=be.loadModel("","grass.png",(-2,-0.75,-2),-2,(0,0,0),True)

player=be.loadModel("capsule","",(0,-0.49,0),1,(0,0,0))
player.addPhysics("dynamic","capsule",size=(.5,1,.5))
player.characterController(acceleration=48,deceleration=55,slopeLimit=45,stepHeight=.2)

body=be.loadModel("","whoisthislol.png",(0,0,0),1,(0,0,0),True)

#Model by MysticKoko: https://ko-fi.com/mystickoko
flametrower=be.loadModel("flametrower.glb","",(0,-0.7,-1),-3,(0,0,0))
body.attachTo(player,0,rotation="copy")

aim0=be.loadHud("aim0.png",(0,0))
aim1=be.loadHud("aim1.png",(0,0))

menu_color=be.loadHud("square",(0,0),(1920,1080),opacity=0.5,color=(0,0,0))

intro_hud=be.loadHud("BURN.png",(0,0),(1920,1080))

creator=be.loadHud("wowwhatasuchgooddeveloperthisguyis.png",(0,180),(1920,900))

radio=be.loadHud("radio.png",(-50,650),(350,500))

#license: Freeware, Non-Commercial
#link: https://www.fontspace.com/fire-torch-font-f158576
font=be.loadFont("FireTorch-1jJoB.otf",64)
text_timer=be.loadText("05:00",font)
clock=be.loadHud(text_timer,(880,20))
text_life=be.loadText("ToyShop Life: 0",font)
amount=be.loadHud(text_life,(20,20))
text_lost=be.loadText("""the toyshop exploded lol
no score for u
press r to reset""",font)
lost=be.loadHud(text_lost,(800,600))
lost.color((255,165,0))
text_win=be.loadText(f"""bruh""",font)
win=be.loadHud(text_win,(600,400))
win.color((255,165,0))

call_text=be.loadText("""SANTA:
THE MISTLETOE INVASION IS COMING, BURN THEM ALL!!11!""",font)
show_call=be.loadHud(call_text,(200,850))
show_call.color((50,50,50))
wall_pos=[(-25,19,87.5),(25,19,87.5),(25.7,19,62),(25.69,19,18),(25.7,19,-26),(25.69,19,-70),(-25.7,19,62),(-25.69,19,18),(-25.7,19,-26),(-25.69,19,-70)]
wall_ang=[(0,0,0),(0,0,0),(0,270,0),(0,270,0),(0,270,0),(0,270,0),(0,90,0),(0,90,0),(0,90,0),(0,90,0)]
wall_pos.extend([(-25,19,-87.5),(25,19,-87.5)])
wall_ang.extend([(0,180,0),(0,180,0)])
walls=ice.instances(wall_pos,wall_ang)
walls.addPhysics("static",size=(164/128,1,1/40))

for leaf in (grass,tree,mistletoe):
    leaf.alphaMode("cutout",.5)
grass.renderDistance(25)
grass.shadowDistance(10)
grass.shadowQuality(0)
tree.renderDistance(85)
tree.shadowDistance(22)
mistletoe.billboard("vertical")


def scatter(model,count,y):
    positions=[(random.randint(-25,25),y,random.randint(-87,87)) for _ in range(count)]
    turns=[(0,random.randrange(360),0) for _ in range(count)]
    return model.staticInstances(positions,turns,cellSize=16)


meadow=scatter(grass,900,-.75)
forest=scatter(tree,180,-.4)
enemies=mistletoe.group()
enemies.reserve(100)
enemies.addPhysics("kinematic",sensor=True)
enemies.collisionLayer(2)
enemies.rule(move=(0,0,4))
audio={name:job.result() for name,job in loading.items()}
wind=be.playSound(audio["wind"],.8,True)
for h in (menu_color,intro_hud,creator,radio,show_call,clock,amount,lost,win):
    h.layer("hud")
for h in (aim0,aim1):
    h.layer("overlay")
    h.anchor(.5,.5)
    h.pos(-32,-36)
clock.anchor(.5,0)
clock.pos(-80,20)
amount.color((255,165,0))
cam=be.camera


def stop_fire():
    global loop
    if loop is not None:
        be.stopSound(loop)
        loop=None
        sparks.emission(0)


def start_round():
    global life,burned,remaining,intro,armed,sprint,loop,display,score
    enemies.clear()
    life,burned,remaining=1000,0,300
    armed=sprint=False
    intro=0
    loop=display=score=None
    player.pos(0,-.49,0)
    player.rotation(0,0,0)
    player.walk(0,0)
    player.velocity(0,0,0)
    cam.pos(player.pos())
    cam.yaw(0)
    cam.pitch(0)
    cam.fov(80)
    flametrower.detach()
    flametrower.pos(0,-.7,-1)
    flametrower.rotation(0,0,0)
    if not flametrower.hasPhysics():
        flametrower.addPhysics("static",sensor=True)
    be.setMouseCap(True)
    return stop_fire


def spawn():
    enemies.spawn((random.randint(-24,24),-.5,-80))


def control():
    global sprint
    dx,dy=be.mousePos()
    player.rotate(0,-dx*.4,0)
    cam.rotate(dx*.4,dy*.4)
    right,_,back=player.axes()
    side=be.keyDown("d")-be.keyDown("a")
    front=be.keyDown("s")-be.keyDown("w")
    running=be.keyDown("left shift")
    if running!=sprint:
        sprint=running
        cam.fov(85 if sprint else 80)
    player.walk(right[0]*side+back[0]*front,right[2]*side+back[2]*front,8 if sprint else 4)
    if be.keyPressed("space"):
        player.jump(3)
    cam.pos(player.pos())


def shoot():
    global loop,burned
    if loop is None:
        loop=be.playSound(audio["fire"],1,True)
        sparks.emission(90)
    start=cam.point(.7,15,10)
    forward=cam.forward()
    sparks.pos(*start)
    sparks.velocity(*(x*5 for x in forward))
    pitch,yaw=(-cam.pitch())%360,(-cam.yaw())%360
    for i,flame in enumerate(flames):
        flame.pos(start)
        flame.rotation(pitch,yaw,0)
        flame.move(-.03*i,.008*i,-.584*i)
    targets=set(be.overlapCone(cam.pos(),forward,25,3.25,mask=2))
    for enemy in flames.hits(enemies):
        if enemy in targets:
            enemies.remove(enemy)
            burned+=1
            be.playSound(audio["attack"],.8)


def update(dt):
    global armed,life,remaining,intro
    control()
    if not armed:
        flametrower.rotate(0,60*dt,0)
        if not player.collidesWith(flametrower):
            return
        armed=True
        flametrower.removePhysics()
        flametrower.rotation(355,190,0)
        flametrower.attachTo(cam,.5,45,30,"copy")
        be.playSound(audio["guitar"],1)
        be.timer(.6,spawn,repeat=True)
    intro+=dt
    if intro>=3:
        remaining=max(0,remaining-dt)
    for index in reversed(enemies.hits(toyshop)):
        enemies.remove(index)
        life-=5
        be.playSound(audio["damage"],.8)
    if life<=0 or remaining<=0:
        if life>0:
            text_win.text("CONGRATS!!!11!\nU SAVD THE TOYSHOP\nNOW SANTA CAN CONTINUE TO SLAVE ELFS\n"
                          "FOR LESS THAN MINIMUM WAGE\n(plot twist: the elfs launched the attack)\n"
                          f"PRESS R TO RESTART\nSCORE: {life*burned}")
        be.playSound(audio["explosion" if life<=0 else "win"],1)
        set_menu(True)
    elif be.mouseBTDown("left"):
        shoot()
    else:
        stop_fire()


def set_menu(on):
    if on:
        stop_fire()
    be.pause(on)
    be.setMouseCap(not on)


def draw_hud():
    global display,score
    if armed and intro<3:
        (intro_hud if intro<1.5 else creator).render()
    if intro>=3:
        if display!=math.ceil(remaining):
            display=math.ceil(remaining)
            minutes,seconds=divmod(display,60)
            text_timer.text(f"{minutes:02d}:{seconds:02d}")
            clock.color((255,0,0) if display<=30 else (255,165,0))
        if score!=(life,burned):
            score=life,burned
            text_life.text(f"ToyShop Life: {life}\nBurned: {burned}")
        clock.render()
        amount.render()
        if 4<=intro<7:
            radio.render()
            show_call.render()
        if not be.isPaused():
            (aim1 if loop is not None else aim0).render()
    if be.isPaused():
        menu_color.render()
        if life<=0:
            lost.render()
        elif remaining<=0:
            win.render()


be.setScene(start_round)
while be.running():
    if life<=0 or remaining<=0:
        if be.keyPressed("r"):
            be.restartScene()
    elif be.keyPressed("escape"):
        set_menu(not be.isPaused())
    if not be.isPaused():
        update(be.deltaTime())
    floor.render()
    meadow.render()
    forest.render()
    body.render()
    toyshop.render()
    walls.render()
    moon.render()
    enemies.render()
    flametrower.render()
    if loop is not None:
        flames.render()
    sparks.render()
    draw_hud()
    be.flip()
be.quit()
