"""Compose the harbor, garden, and desert editions from the painted bottle and glass."""
from copy import deepcopy
from math import atan2, cos, exp, pi, sin
from pathlib import Path
from random import Random
import re
from xml.etree import ElementTree as ET

from canvas_coverage import coverage_strokes
from palette_order import palette_walk, value
from stroke_flow import trace_stroke, turn_toward

SVG = 'http://www.w3.org/2000/svg'
ET.register_namespace('', SVG)
HERE = Path(__file__).parent


def element(tag, **attrs):
    return ET.Element(f'{{{SVG}}}{tag}', {k.replace('_', '-'): str(v) for k, v in attrs.items()})


def named(root, name):
    return next(e for e in root.iter() if e.get('id') == name)


def trace(points):
    return 'M' + 'L'.join(f'{x:.1f} {y:.1f}' for x, y in points)


class Brush:
    def __init__(self, seed):
        self.random = Random(seed)
        self.paths = []

    def line(self, d, color, width, opacity=1):
        self.paths.append(element('path', d=d, stroke=color, stroke_width=f'{width:.2f}',
                                  opacity=opacity, pathLength=1, **{'class': 'mark'}))

    def bands(self, count, low, high, palette, width, wave, extent=(0, 540)):
        left, right = extent
        for i in range(count):
            y = low + (high - low) * i / max(1, count - 1)
            x0, x1 = left, right
            if i % 2:
                x0, x1 = x1, x0
            points = [(x, y + wave * sin(x / 128 + i * .12) + wave * .3 * sin(x / 57 - i / 9))
                      for x in (x0 + (x1 - x0) * step / 25 for step in range(26))]
            self.line(trace(points), palette[i % len(palette)], width)

    def flecks(self, count, region, palette, width, length):
        left, top, right, bottom = region
        r = self.random
        for i in range(count):
            x, y = r.uniform(left, right), r.uniform(top, bottom)
            size = r.uniform(*length)
            self.line(f'M{x:.1f} {y:.1f}q{size*.51:.1f} {r.uniform(-8,5):.1f} '
                      f'{size:.1f} {r.uniform(-4,3):.1f}', r.choice(palette),
                      r.uniform(*width), .78)

    def ring(self, x, y, rx, ry, color, width, start=0, end=2*pi):
        points = [(x + rx*cos(a), y + ry*sin(a))
                  for a in (start + (end-start)*i/33 for i in range(34))]
        self.line(trace(points), color, width)

    def flowers(self, centers, palette, petals, size):
        r = self.random
        for x, y in centers:
            for i in range(petals):
                a=i*2*pi/petals+r.uniform(-.12,.12)
                l=size*r.uniform(.66,1.24)
                dx,dy=l*cos(a),l*sin(a)
                self.line(f'M{x:.1f} {y:.1f}q{dx*.4-dy*.32:.1f} {dy*.42+dx*.32:.1f} '
                          f'{dx:.1f} {dy:.1f}', palette[i % len(palette)], l*.42)
            self.line(f'M{x-3:.1f} {y:.1f}q3 -5 7 0', '#4d2639', size*.25)


def sprig(b, x, y, tip_x, tip_y, leaves, palette, reach, slender=False):
    dx,dy=tip_x-x,tip_y-y
    b.line(f'M{x} {y}Q{x+dx*.18:.1f} {y+dy*.53:.1f} {tip_x} {tip_y}',palette[0],3.1)
    for i in range(leaves):
        t=(i+.9)/(leaves+1)
        cx=x+dx*(.36*t+.64*t*t)
        cy=y+dy*t
        length=reach*(1.1-.66*t)
        for side in (-1,1):
            b.line(f'M{cx:.1f} {cy:.1f}q{side*length*.66:.1f} {-length*.16:.1f} '
                   f'{side*length:.1f} {-length*.72:.1f}',palette[1+(i+(side>0))%(len(palette)-1)],
                   1.9 if slender else 3.1)


def fennel(b, x, y, tip_x, tip_y, spread):
    b.line(f'M{x} {y}Q{x+13} {y-102} {tip_x} {tip_y}', '#829388',3.2)
    for i in range(9):
        a=pi*(1.08+.84*i/8)
        dx,dy=spread*cos(a),spread*.58*sin(a)
        b.line(f'M{tip_x} {tip_y}q{dx*.54:.1f} {dy*.20:.1f} {dx:.1f} {dy:.1f}', '#9da98a',1.5)
        b.line(f'M{tip_x+dx-3:.1f} {tip_y+dy:.1f}q3 -2 7 0', '#dfc880',2.8)


def hibiscus(b, x, y, size, turn, tilt, opacity):
    # Build each petal from a shadow stroke, a broad middle, and a lit curl.
    for petal in range(5):
        angle=petal*2*pi/5+turn
        scale=(1.02,.85,1.12,.78,.94)[petal]
        dx,dy=size*cos(angle)*scale,size*tilt*sin(angle)*scale
        lit=(1-sin(angle))*.5
        core='#d94e5d' if lit>.57 else '#a73752'
        edge='#ff9a7d' if lit>.72 else '#bf5263' if lit>.29 else '#8e3b56'
        for shift,color,width,reach in [(-.31,'#652b48',.40,.9),
                                        (.03,core,.44,1),
                                        (.31,edge,.18,.89)]:
            bend_x=dx*.48-dy*shift
            bend_y=dy*.49+dx*shift
            tip_x=(dx-dy*shift*.7)*reach
            tip_y=(dy+dx*shift*.7)*reach
            b.line(f'M{x} {y}Q{x+bend_x:.1f} {y+bend_y:.1f} {x+tip_x:.1f} {y+tip_y:.1f}',
                   color,size*width,opacity)
    b.line(f'M{x} {y}q{size*.23:.1f} {-size*.58:.1f} {size*.71:.1f} {-size*.73:.1f}', '#f5b375',3.2,opacity)


def grain(b, count, near, palette, low=670, high=959):
    # Short grain follows the table plane and fans outward toward the viewer.
    for i in range(count):
        t=i/max(1,count-1)
        y=low+(high-low)*t
        x=18+(i*79)%503
        direction=atan2(-(7+t*14), (62+abs(x-near)*.45)) if x<near else atan2(7+t*14, 65+abs(x-near)*.45)
        reach=37+(i*41)%109
        dx,dy=reach*cos(direction),reach*sin(direction)
        b.line(f'M{x} {y:.1f}q{dx*.50-dy*.09:.1f} {dy*.49+dx*.035:.1f} {dx:.1f} {dy:.1f}',
               palette[i%len(palette)],2.1+i%4*.85,.65+t*.17)


# Guide points lie along the existing painted forms, in canvas coordinates.
TREE_CONTOURS = [
    [(-36,12),(-6,250),(18,463),(39,695)],
    [(35,0),(42,231),(67,446),(93,695)],
    [(162,42),(150,247),(126,472),(110,695)],
    [(187,-35),(205,218),(215,453),(235,695)],
    [(392,-19),(373,200),(354,425),(332,695)],
    [(454,1),(448,226),(433,457),(419,695)],
    [(558,-26),(544,207),(518,444),(494,695)],
    [(205,396),(158,304),(107,248),(43,203)],
    [(352,418),(397,296),(448,219),(510,184)],
]
GARDEN_CONTOURS = [
    [(27,690),(67,482),(79,283),(47,164)],
    [(96,690),(132,536),(147,354),(115,266)],
    [(157,690),(218,442),(220,244),(183,121)],
    [(362,696),(407,468),(430,284),(382,174)],
    [(447,690),(495,528),(511,376),(467,268)],
    [(496,690),(536,530),(518,357)],
]
HARBOR_CONTOURS = [
    [(-20,462),(140,471),(287,468),(425,473),(560,466)],
    [(-10,507),(148,517),(299,511),(432,519),(560,509)],
    [(-12,569),(154,578),(319,564),(560,575)],
]
RIDGE_CONTOURS = [
    [(0,438),(88,394),(151,410),(234,404),(320,353),(388,327),(455,337),(540,391)],
    [(0,457),(76,419),(133,407),(163,422),(231,448),(311,462),(413,425),(540,467)],
    [(0,567),(66,552),(133,507),(222,479),(283,516),(344,542),(441,513),(540,558)],
    [(428,437),(465,471),(457,520),(434,567),(462,661)],
]


def landscape_flow(motif, x, y, fallback):
    contours = {'woods': TREE_CONTOURS, 'water': HARBOR_CONTOURS,
                'garden': GARDEN_CONTOURS, 'desert': RIDGE_CONTOURS}[motif]
    nearest = 56**2
    angle = fallback
    for contour in contours:
        for (ax,ay),(bx,by) in zip(contour,contour[1:]):
            dx,dy=bx-ax,by-ay
            t=max(0,min(1,((x-ax)*dx+(y-ay)*dy)/(dx*dx+dy*dy)))
            distance=(x-ax-dx*t)**2+(y-ay-dy*t)**2
            if distance<nearest:
                nearest=distance
                angle=atan2(dy,dx)
    weight=max(0,1-nearest**.5/56)*.85
    if motif in ('water','desert'):
        cx,cy,radius = (144,188,62) if motif=='water' else (369,203,77)
        dx,dy=x-cx,(y-cy)*1.13
        halo=max(0,1-abs((dx*dx+dy*dy)**.5-radius)/radius)*.78
        if halo>weight:
            return atan2(dy,dx)+pi/2,halo
    return angle,weight


def underpaint(brush, palette, motif):
    """Build the ground by pigment, working across neighboring patches."""
    r=brush.random
    colors=[tuple(int(color[i:i+2],16) for i in (1,3,5)) for color in palette]
    colors=[tuple(round(a+(b-a)*step/6) for a,b in zip(left,right))
            for left,right in zip(colors,colors[1:]) for step in range(6)] + colors[-1:]
    for top in range(0,52,8):
        columns=range(0,16,4)
        if top//8%2:
            columns=reversed(columns)
        for left in columns:
            strokes=[]
            for row in range(top,min(top+8,52)):
                for column in range(left,left+4):
                    x=column*36+3*sin(row*1.9+column*.58)+r.uniform(-2,2)
                    y=row*14.4+4*sin(x/100+row*.2)+r.uniform(-2,2)
                    h=y/735
                    if motif=='woods':
                        h+=.11*sin(x/98+h*1.6)
                        angle=.17*sin(x/58+y/118)
                    elif motif=='water':
                        h+=.075*cos(x/126-h*8)
                        angle=.23*sin(x/100-y/120)*max(0,1-h)
                    elif motif=='garden':
                        h+=.09*cos(x/103+y/143)
                        angle=.17*cos(x/96+y/126)
                    else:
                        glow=exp(-((x-369)/185)**2-((y-258)/188)**2)
                        h+=.22*glow+.05*sin(x/128+h*2.6)
                        angle=.19*sin(x/93-h*3.4)
                    mix=max(0,min(len(colors)-1,round(h*(len(colors)-1))))
                    reach=r.uniform(41,43)
                    angle+=r.uniform(-.12,.12)
                    strokes.append((mix,x,y,angle,reach,r.uniform(21.5,24.5)))
            for i in palette_walk([stroke[0] for stroke in strokes],4,key=lambda j:value(colors[j])):
                mix,x,y,angle,reach,width=strokes[i]
                def flow(px,py):
                    tangent,weight=landscape_flow(motif,px,py,angle)
                    # Keep adjacent ground passes overlapping. The later marks
                    # can turn fully into the narrower contour.
                    return turn_toward(angle,tangent,.85),weight
                heading=turn_toward(angle,*flow(x,y))
                route=trace_stroke(x,y,heading,reach,flow)
                if i%2:
                    route.reverse()
                pigment='#'+''.join(f'{channel:02x}' for channel in colors[mix])
                brush.line(trace(route),pigment,width)
                brush.paths[-1].set('data-paint-order','fixed')
    brush.underpaint_count=len(brush.paths)


def glade(b):
    underpaint(b,['#172e35','#1b393c','#224444','#254f48','#315a4b'],'woods')
    trees=[(-36,12,39,34),(35,0,93,25),(162,42,110,13),(187,-35,235,31),
           (392,-19,332,29),(454,1,419,17),(558,-26,494,36)]
    for i,(x,top,foot,width) in enumerate(trees):
        bend=(foot-x)*.82 + (-22 if i%2 else 24)
        b.line(f'M{x} {top}Q{x+bend} 287 {foot} 695',
               ['#244443','#2d5148','#294b45'][i%3],width,.73)
        b.line(f'M{x-width*.28:.1f} {top+45}Q{x+bend-8:.1f} 245 {foot-7} 575',
               ['#486652','#42614e','#35564a'][i%3],width*.24,.72)
        side=-1 if i%2==0 else 1
        b.line(f'M{x+bend:.1f} 338Q{x+side*36} 215 {x+side*93} {147+i%3*37}',
               '#36564b',width*.23,.62)
    b.line('M385 133Q420 89 475 62','#35594c',7,.54)
    # Place warm light through the canopy, with branching marks pointing inward.
    canopy=[(30,116,105,194),(152,220,193,267),(318,197,280,242),(499,109,440,161),
            (75,508,138,462),(493,525,430,476)]
    for pocket,(x,y,tx,ty) in enumerate(canopy):
        for j in range(4):
            sx,sy=x+(j-1)*12,y+j*13
            ex,ey=tx+j*8,ty+j*7
            b.line(f'M{sx} {sy}Q{(sx+ex)/2+13:.1f} {sy-13} {ex} {ey}',
                   ['#2e594b','#477458','#698356','#968c55'][(pocket+j)%4],
                   3+j*1.1,.66)
    for x,y,tx,ty,reach in [(38,683,78,310,39),(115,670,77,455,33),(442,699,405,373,51),
                            (516,694,478,337,46),(373,704,391,449,34),(17,714,21,461,34)]:
        sprig(b,x,y,tx,ty,8,['#56755b','#709670','#85a56b','#547d63'],reach)
    for x,y,side in [(61,214,1),(104,200,-1),(147,164,1),(361,197,-1),
                     (437,168,-1),(478,143,1),(90,473,1),(464,460,-1)]:
        b.line(f'M{x} {y}q{side*15} 4 {side*29} 21','#476e52',5.4,.67)
        b.line(f'M{x+side*3} {y+2}q{side*13} 5 {side*24} 17','#a09652',2.1,.60)
    lights=[(63,276),(102,374),(139,245),(226,319),(270,466),(308,218),
            (338,373),(394,302),(431,475),(468,221),(501,530)]
    for i,(x,y) in enumerate(lights):
        intensity=.44+.13*(i%4)
        b.line(f'M{x-6} {y+1}q5 -4 11 -3','#9ba765',8+i%3*2,intensity*.30)
        b.line(f'M{x-3} {y}q3 -2 7 -1','#c6bc70',4.1,intensity*.72)
        b.line(f'M{x} {y}l{1.5+i%3} -1','#f3db87',1.7+i%3*.5,intensity)
    b.bands(13,642,977,['#50674c','#576848','#5d6a4b','#62704d'],36,7,(-56,604))
    grain(b,21,223,['#818253','#a39661','#58745a','#797649'])


def harbor(b):
    underpaint(b,['#202e56','#233b66','#263962','#2f4d75'],'water')
    # Wind wraps around the crescent, opening into longer arcs above the harbor.
    sky=[(-38,22,122,70),(22,64,145,100),(149,91,229,77),(263,112,371,66),
         (-5,135,63,139),(183,151,260,107),(296,181,395,116),(399,133,532,82),
         (-35,215,50,264),(154,285,258,246),(278,276,389,231),(408,232,562,179),
         (0,323,92,350),(101,369,209,334),(222,343,344,301),(364,329,513,249),
         (13,398,98,419),(108,423,227,399),(251,421,359,377),(368,398,552,343),
         (19,37,85,55),(275,58,378,20),(424,72,551,40),(149,302,221,281),(292,463,383,433)]
    for i,(x0,y0,x1,y1) in enumerate(sky):
        lift=(8+i%5*5)*max(.18,1-(y0/500)**2)
        d=f'M{x0} {y0}Q{(x0+x1)/2:.1f} {(y0+y1)/2-lift:.1f} {x1} {y1}'
        b.line(d,['#315881','#3a6191','#4a75a3','#667fa4','#43638b'][i%5],2.4+(i*7)%6,(.58+(i%3)*.12)*(.55 if 310<x0<507 and y0<400 else 1))
    for i in range(22):
        angle=(i%11)*2*pi/11 + .22*sin(i*2.3)
        radius=51+(i//11)*19+4*sin(i*1.7)
        b.ring(142+3*(i%3),191-i%4,radius,radius*.90,
               ['#647eab','#8199bd','#9fa6bc','#ad9d8c'][i%4],2.1+i%3*.6,
               angle,angle+.29+(i%5)*.12)
    for i in range(14):
        y=155+i*5.2
        dy=y-191
        left=141-(max(0,38**2-dy**2))**.5
        right=157-(max(0,34**2-(y-182)**2))**.5
        if i>10: right=max(right,left+7)
        b.line(f'M{left:.1f} {y:.1f}Q{(left+right)/2:.1f} {y-2:.1f} {right:.1f} {y-1:.1f}',
               ['#ffe6a3','#efc675','#f4d297'][i%3],6)
    b.bands(6,466,677,['#385f85','#41698d','#375b88','#416488'],40,4,(-42,585))
    for i in range(16):
        y=501+i*11
        left=-20+(i*131)%440
        reach=49+(i*37)%114
        b.line(f'M{left} {y}q{reach*.43:.1f} {-6-i%4*2} {reach} {-4+i%5}',
               ['#6785a4','#537ba3','#8495a4','#274b73'][i%4],3.4+i%3*1.2,.77)
    for i in range(10):
        x=20+i*47
        y=481+13*sin(i*.92)
        b.line(f'M{x-17} {y+8:.1f}q14 8 34 -2','#243451',6.4)
        b.line(f'M{x} {y+7:.1f}v{-17-i%4*4}', '#d3bb89', 1.7)
    # The moon's reflection widens toward the sill, between cool wave troughs.
    for i in range(36):
        y=492+i*4.4
        center=142+13*sin(i*.83)+i*1.87
        reach=5+i*.87
        x=center-reach/2
        palette=['#bd895f','#e8b477','#f1c783','#8096a8'] if i%3 else ['#6d8faa','#708ca7','#a1a3a4']
        b.line(f'M{x:.1f} {y:.1f}q{reach*.47:.1f} {-2.1-i%3:.1f} {reach:.1f} -1',
               palette[i%len(palette)],1.7+i%4*.8,.80)
    for x,y,tx,ty,radius in [(17,679,58,391,32),(70,671,103,454,25),
                              (496,678,464,439,34),(536,676,517,365,40)]:
        fennel(b,x,y,tx,ty,radius)
    b.bands(12,659,972,['#38546a','#3d5e75','#405c70','#456075'],37,4,(-60,610))
    grain(b,22,245,['#66879d','#838c91','#426580','#a08670'])


def garden(b):
    underpaint(b,['#30263d','#3d293e','#492c43','#533243'],'garden')
    # Tilt foliage marks along the stems, away from the flowers' radial curves.
    knots=[(42,282,-1),(98,350,1),(166,234,-1),(313,210,1),(380,285,-1),
           (421,402,1),(481,441,-1)]
    for i in range(19):
        x,y,side=knots[i%len(knots)]
        spread=11+(i%4)*5
        root_x=x+(i//7)*side*13
        root_y=y+(i//7)*34
        b.line(f'M{root_x} {root_y}q{side*spread*.63:.1f} {-spread*.3:.1f} '
               f'{side*spread*1.7:.1f} {-spread*1.8:.1f}',
               ['#60444e','#687358','#793d52','#946d61','#4a5a49'][i%5],3.9+i%4,.74)
    for x,y,tx,ty,reach in [(22,700,38,405,34),(502,695,479,260,40),(436,696,446,321,28),
                            (362,698,384,442,27),(104,697,74,399,32)]:
        sprig(b,x,y,tx,ty,7,['#456854','#78a073','#557b61','#9c9866'],reach)
    for x,y,size,turn,tilt,opacity in [
        (47,164,38,-.7,.81,.88),(115,266,29,-1.5,.37,.73),(183,121,27,-.1,.44,.25),
        (382,174,41,-1.9,.65,.82),(467,268,51,-.5,.95,1),(518,357,30,.3,.31,.67),
    ]:
        b.line(f'M{x-20} 679Q{x+73} {y+183} {x} {y}', '#6b795f',3.1)
        hibiscus(b,x,y,size,turn,tilt,opacity)
    for i in range(17):
        x=290+i*7
        y=402+i*3.8+43*sin(i*.61)
        b.line(f'M{x:.1f} {y:.1f}q4 -6 9 -1','#aa4c55' if i%2 else '#cf6763',4.6)
    b.bands(13,645,972,['#6e404d','#754653','#784b54','#684251'],34,6,(-55,600))
    grain(b,21,247,['#8c5760','#a76162','#77505c','#b27969'],651)


def desert(b):
    underpaint(b,['#252951','#353458','#5b4166','#a25b6b','#ca7765','#de945d',
                  '#e8aa63','#be7157','#935257','#674359'],'desert')
    r=b.random
    sun_x,sun_y=369,203

    # Short arcs follow the hot air around the sun and open toward the horizon.
    for radius,colors,count in [
        (55,['#ffd37e','#efa35e','#df865f'],15),
        (76,['#ed9b60','#cb6d69','#e6a072'],17),
        (107,['#bd626f','#a85b76','#e29674'],19),
        (146,['#8e5479','#ad6589','#d2837e'],18),
        (196,['#66517d','#885b86','#aa6a87'],18),
        (250,['#544c78','#745986','#aa6b91'],17),
    ]:
        for i in range(count):
            angle=2*pi*(i+r.uniform(-.46,.46))/count
            spread=r.uniform(18,49)/radius
            rx=radius*r.uniform(.84,1.14)
            b.ring(sun_x+(radius-55)*.21,sun_y-(radius-55)*.11,
                   rx,rx*r.uniform(.66,.84),r.choice(colors),r.uniform(3.4,10.8),
                   angle,angle+spread)
    for i in range(15):
        y=sun_y-34+i*4.8
        half=max(3,(38**2-(y-sun_y)**2)**.5)
        b.line(f'M{sun_x-half:.1f} {y+1:.1f}Q{sun_x} {y-5:.1f} {sun_x+half:.1f} {y:.1f}',
               ['#ffe8a1','#ffd477','#ffba58'][i%3],6.3)

    ridges=[
        ([(0,438),(88,394),(151,410),(234,404),(320,353),(388,327),(455,337),(540,391)],
         ['#4e436b','#715378','#bd787c']),
        ([(0,457),(76,419),(133,407),(163,422),(231,448),(311,462),(413,425),(540,467)],
         ['#493f63','#6c4969','#d48776']),
        ([(0,567),(66,552),(133,507),(222,479),(283,516),(344,542),(441,513),(540,558)],
         ['#574566','#845477','#cc806d']),
    ]
    for layer,(ridge,colors) in enumerate(ridges):
        for i in range(7):
            rise=i*(14+layer)+4*sin(i*1.1+layer)
            points=[(x,y+rise+5*sin(j*1.2+i*.33)) for j,(x,y) in enumerate(ridge)]
            b.line(trace(points),colors[0 if i<3 else 1],26)
        for (x0,y0),(x1,y1) in zip(ridge,ridge[1:]):
            for j in range(2):
                t=(j+r.uniform(.12,.87))/2
                x=x0+t*(x1-x0)
                y=y0+t*(y1-y0)+r.uniform(7,58)
                dx=r.uniform(8,23)
                dy=r.uniform(7,18)*(1 if y1>y0 else -1)
                b.line(f'M{x:.1f} {y:.1f}q{dx*.48:.1f} {dy*.18:.1f} {dx:.1f} {dy:.1f}',
                       r.choice(colors[1:]),r.uniform(2.8,6.8),r.uniform(.59,.91))

    # A sunlit track bends across the cooler rock before disappearing behind the glass.
    for i in range(8):
        offset=i*4.1
        b.line(f'M{424+offset*.2:.1f} {442+offset*.24:.1f}'
               f'Q{494+offset*.6:.1f} 484 {441+offset*.86:.1f} {539+offset*.4:.1f}'
               f'T{458+offset*1.24:.1f} 672',
               ['#c48466','#ac6c64','#da9c70'][i%3],6.5+i*.51,.84)

    b.bands(12,647,969,['#885749','#9c634f','#aa704e','#b57852'],43,6,(-55,600))
    for i in range(24):
        y=661+i*12.6
        center=154+(y-810)*.23
        x=center+r.uniform(-105,170)
        reach=r.uniform(14,50)
        b.line(f'M{x:.1f} {y:.1f}q{reach*.5:.1f} {-7-i%3:.1f} {reach:.1f} {-8+i%7:.1f}',
               r.choice(['#db985f','#e9ae70','#c78664','#805767']),r.uniform(2.7,7.5),.76)
    for x,y,tx,ty in [(24,722,70,569),(507,720,458,526)]:
        sprig(b,x,y,tx,ty,5,['#454c57','#6c7869','#8a956f','#c0a474'],36,slender=True)


def landscape_hatching(slug, brush):
    """Lay short loaded marks along the forms already blocked into the landscape."""
    r = brush.random
    motif={'chloris-verte':'woods','boheme-bleue':'water','crimson':'garden','detour':'desert'}[slug]

    def passage(count, bounds, palette, direction, length=(13,37), width=(2.5,6.5)):
        left, top, right, bottom = bounds
        # Work one mixture through a patch before loading the next pigment.
        marks = []
        for _ in range(count):
            x,y = r.uniform(left,right),r.uniform(top,bottom)
            paint = (int(x/96)+int(y/73)+r.randrange(3)) % len(palette)
            marks.append((paint,x,y))
        for paint,x,y in sorted(marks):
            angle = direction(x,y) + r.uniform(-.18,.18)
            reach = r.uniform(*length)
            def flow(px,py):
                tangent,weight=landscape_flow(motif,px,py,direction(px,py))
                return tangent,max(.38,weight)
            heading=turn_toward(angle,*flow(x,y))
            brush.line(trace(trace_stroke(x,y,heading,reach,flow)),
                       palette[paint],r.uniform(*width),r.uniform(.48,.89))

    if slug == 'chloris-verte':
        def branch(x,y):
            return pi*.44 + .44*sin(x/73+y/124)
        passage(185,(-12,18,540,499),['#254945','#32574d','#426656','#527455'],branch)
        passage(110,(0,414,540,698),['#39614d','#527856','#698655','#8f8a58'],
                lambda x,y: pi*.54+.62*sin(x/59+y/88),(11,29))
        passage(125,(0,686,539,956),['#55684c','#758252','#65784e','#9f8c59'],
                lambda x,y: .44*sin((x-190)/148)+(y-770)/850,(13,39))
        passage(48,(46,144,495,370),['#75905f','#9b9a59','#b4ac69'],
                lambda x,y: .39+sin(x/84-y/113)*.62,(7,19),(1.8,3.5))
    elif slug == 'boheme-bleue':
        def sky(x,y):
            dx,dy=x-144,y-188
            distance=(dx*dx+dy*dy)**.5
            tangent=(atan2(dy,dx)+pi) % pi - pi/2
            influence=max(0,1-abs(distance-68)/65)
            wind=.2*cos(x/105+y/75)-.26
            return wind*(1-influence)+tangent*influence
        passage(181,(-14,15,548,474),['#35598b','#486696','#5276a4','#687da3'],sky)
        passage(115,(-11,491,541,653),['#3e668e','#6284a1','#7796ae','#486c9a'],
                lambda x,y: .10*sin(x/61+y/33),(16,38))
        passage(99,(0,678,540,958),['#42647c','#52758a','#6d8b91','#8a8f86'],
                lambda x,y: .32*sin((x-195)/155+y/109),(12,32))
        passage(73,(99,501,217,664),['#b29373','#c79f70','#e3b976','#8195a8'],
                lambda x,y: .09*sin(y/30),(8,23),(1.8,4.4))
    elif slug == 'crimson':
        def growth(x,y):
            return pi*.62 + .62*sin(x/91+y/126)
        passage(160,(-8,65,544,610),['#4d374b','#624154','#583c51','#71515c'],growth)
        passage(113,(0,334,536,699),['#525747','#706452','#78575c','#997163'],
                lambda x,y: pi*.56+.71*cos(x/98-y/153),(10,25),(2.1,5.7))
        passage(130,(-8,693,548,966),['#774b56','#92585b','#aa6b65','#a87969'],
                lambda x,y: .44*sin(x/180+y/144),(12,37))
        passage(65,(376,149,538,355),['#8e4b5b','#b45d63','#d47969'],
                lambda x,y: .45+sin(x/73-y/92)*.72,(7,15),(1.8,3.2))
    else:
        def air(x,y):
            dx,dy=x-369,(y-203)*1.2
            return atan2(dy,dx)+pi/2 + .27*sin(x/166-y/110)
        passage(161,(-10,12,548,351),['#4b456e','#6b507c','#985e86','#b27790'],air)
        passage(125,(-10,391,545,650),['#5e4b70','#775578','#9a667e','#c3847d'],
                lambda x,y: -.45+.68*sin(x/71+y/143),(14,39))
        passage(131,(0,674,540,957),['#a6735f','#be8463','#d49262','#895b62'],
                lambda x,y: .41*sin((x-250)/211)+(y-800)/1250,(10,37))
        passage(51,(270,130,466,276),['#d68b74','#e9a870','#f8c47e'],
                air,(7,19),(1.9,3.5))
        passage(43,(247,374,519,472),['#614f77','#84648a','#a16d83','#c18b86'],
                lambda x,y:-.4+.57*sin(x/126+y/129),(10,29),(3.2,6.4))
        passage(37,(0,461,321,571),['#5a496e','#795577','#a1697b','#bd7f79'],
                lambda x,y:.32*cos(x/64-y/122),(12,31),(3.0,6.3))
        # Short, offset strokes restore the sun's solid body against the moving halo.
        for row in range(12):
            y=172+row*5.4
            half=(38**2-(y-203)**2)**.5
            for column in range(3):
                x=369-half+column*(2*half/3)+r.uniform(-1.6,1.6)
                reach=2*half/3+2.4
                dy=r.uniform(-2.5,1.5)
                pigment=['#ffd175','#ffe29a','#f4b35c'][(row+column)%3]
                brush.line(f'M{x:.1f} {y:.1f}q{reach*.48:.1f} {dy-2:.1f} {reach:.1f} {dy:.1f}',
                           pigment,r.uniform(4.7,7.1),.91)



def contact_shadows(b, centers, color, reflected):
    # Tight, deep contact with the table opens into cooler, lower-contrast paint.
    for x,y,radius in centers:
        for i in range(6):
            spread=radius*(.41+.105*i)
            lateral=radius*.24*i/5
            start=x-spread*.64+lateral
            end=x+spread+lateral
            level=y+1.85*i
            b.line(f'M{start:.1f} {level:.1f}Q{x+lateral:.1f} {level+4+i*1.65:.1f} {end:.1f} {level-3:.1f}',
                   color if i<4 else reflected,5.1-i*.28,.73-i*.075)


def bristle_masks(defs, paths):
    for index, line in enumerate(paths):
        width = float(line.get('stroke-width'))
        if width < 25:
            continue
        id = f'landscape-brush-{index}'
        mask = element('mask', id=id, maskUnits='userSpaceOnUse', x=0, y=0, width=540, height=960,
                       style='mask-type:alpha')
        bundle = element('g', data_start=line.attrib.pop('data-start'),
                         data_duration=line.attrib.pop('data-duration'))
        stride = width / 7
        bristle_width = stride * (1.68 if width >= 78 else 1.2)
        for bristle in range(7):
            dy = (bristle - 3) * stride
            lag = .004 + abs(bristle - 3) * .003 + (bristle * 7 % 11) * .0018
            bundle.append(element('path', d=line.get('d'), stroke_width=f'{bristle_width:.2f}',
                                  pathLength=1, transform=f'translate(0 {dy:.2f})',
                                  style=f'--lag:{lag:.4f}', **{'class': 'bristle'}))
        mask.append(bundle)
        defs.append(mask)
        line.set('mask', f'url(#{id})')


def foreground(b, kind, count):
    if kind == 'chloris-verte':
        for x,y,tx,ty,reach in [(90,920,226,837,24),(113,924,267,857,20),(142,925,289,888,23),(165,919,319,858,21)]:
            sprig(b,x,y,tx,ty,12,['#496b51','#729365','#91a970','#597a5a'],reach)
        b.flecks(count-len(b.paths),(72,829,345,930),['#728660','#a09d6a','#8c9c72'],(1,2),(5,18))
    elif kind == 'boheme-bleue':
        # Lemon peel and a silver-blue ribbon on the sill.
        for i in range(25):
            b.ring(169,865,21+i*.92,10+i*.54,['#b89664','#e9c67e','#f3d28e'][i%3],2.3,.16,5.7)
        b.flecks(count-len(b.paths),(73,807,295,924),['#7893a1','#9ca6a0','#c8b37e'],(1.2,2.1),(5,25))
    elif kind == 'crimson':
        for x,y in [(112,886),(151,848),(193,897),(236,846),(264,890),(305,858)]:
            b.line(f'M317 950Q{x+20} {y+35} {x} {y}', '#667357', 2.5)
        b.flowers([(112,886),(151,848),(193,897),(236,846),(264,890),(305,858)],
                  ['#9d394e','#c84e61','#e56c72','#a7384e','#ed8580'],9,19)
        b.flecks(count-len(b.paths),(94,858,324,948),['#857b67','#99616a','#d28781'],(1.1,2),(4,18))
    else:
        for x,y,rx,ry in [(111,892,42,21),(229,909,35,18)]:
            for i in range(16):
                b.ring(x,y,rx-i*1.5,ry-i*.75,['#e4ad68','#d89152','#f1c377'][i%3],2.6,.25,4.9)
        sprig(b,263,936,372,854,15,['#5d6547','#758052','#8f9358'],19,slender=True)
        b.flecks(count-len(b.paths),(72,832,390,946),['#91604c','#ca935c','#e2ab70'],(1.1,2.5),(6,19))


def accent_still_life(slug, seed):
    marks=Brush(seed+603)
    r=marks.random
    if slug=='chloris-verte':
        # Slender olive leaves flash silver as the sprig turns into the light.
        for x,y,tx,ty in [(359,933,504,823),(372,932,514,875)]:
            bend=(x+tx)*.48
            marks.line(f'M{x} {y}Q{bend:.1f} {y-44} {tx} {ty}','#7b8050',2.8)
            for i in range(1,9):
                t=i/9
                sx=x+(tx-x)*t
                sy=y+(ty-y)*t-13*sin(pi*t)
                for side in (-1,1):
                    dx=r.uniform(11,23)*side+7
                    dy=-r.uniform(10,23)
                    color=r.choice(['#496e52','#6f906a','#a1ad76','#c6c08a'])
                    marks.line(f'M{sx:.1f} {sy:.1f}q{dx*.63:.1f} {dy*.12:.1f} {dx:.1f} {dy:.1f}',
                               color,r.uniform(2.3,5.2),.87)
        for x,y in [(426,883),(451,880),(483,858)]:
            marks.line(f'M{x} {y}q3 -7 10 -9','#3e5142',7)
            marks.line(f'M{x+3} {y-2}q2 -3 5 -4','#a3a574',1.9)
    elif slug=='boheme-bleue':
        # The ochre curl catches the moonlight against a few strokes of cobalt glaze.
        for cx,cy,rx,ry,a0,a1 in [(169,876,51,16,.2,2.88),(167,878,61,23,.34,2.92),
                                   (168,883,57,25,.48,2.56),(168,871,59,19,3.20,5.9)]:
            for j in range(8):
                angle=a0+(a1-a0)*(j+r.uniform(-.13,.13))/8
                marks.ring(cx,cy,rx+r.uniform(-2,2),ry+r.uniform(-1.5,1.5),
                           r.choice(['#8bb1c4','#bad0ca','#547cab','#6f96b6']),
                           r.uniform(1.7,4.7),angle,angle+r.uniform(.20,.4))
        for i in range(9):
            x,y=138+i*6+r.uniform(-2,2),897+i%3
            marks.line(f'M{x:.1f} {y}q7 1 15 -1',r.choice(['#375271','#5d7e9f','#9ca99d']),2.4,.73)
        for x,y in [(143,861),(156,854),(182,856),(193,865)]:
            marks.line(f'M{x} {y}q3 -2 7 1','#f6d393',2.8,.94)
    elif slug=='crimson':
        # Paint a face-up flower and curled loose petals with red against green.
        cx,cy=419,886
        marks.line('M350 933Q382 907 416 888','#74815d',3.6)
        marks.line('M380 913q-11 -14 -32 -13','#8b9564',5.3,.9)
        marks.line('M390 901q12 3 24 16','#627c62',5.2,.87)
        hibiscus(marks,cx,cy,33,-.71,.56,.94)
        for x,y,dx,dy in [(454,924,13,-8),(483,904,15,-3),(385,861,-13,-7),(442,847,10,-11)]:
            for i in range(4):
                marks.line(f'M{x+i*1.7:.1f} {y+i*1.6:.1f}q{dx*.65:.1f} {dy-6+i:.1f} {dx} {dy}',
                           ['#973849','#c34a54','#d56563','#f0907a'][i],3.5-i*.42,.86)
    else:
        # A fallen sunflower head warms the foreground beneath the violet mesas.
        cx,cy=435,911
        marks.line('M360 949Q398 931 434 911','#687759',4.9,.9)
        marks.line('M389 935q-8 -16 -27 -17','#8c8a59',6.2,.92)
        for i in range(18):
            a=i*2*pi/18+r.uniform(-.10,.10)
            dx,dy=cos(a),sin(a)*.67
            x,y=cx+dx*13,cy+dy*13
            reach=r.uniform(15,26)
            marks.line(f'M{x:.1f} {y:.1f}q{dx*reach*.61-dy*4:.1f} {dy*reach*.58+dx*4:.1f} '
                       f'{dx*reach:.1f} {dy*reach:.1f}',
                       r.choice(['#e9b75a','#ffd47e','#d89445','#c97846']),r.uniform(3.6,6.4))
        for i in range(28):
            a=i*2.39996
            reach=13*(i/28)**.5
            x,y=cx+cos(a)*reach,cy+sin(a)*reach*.68
            marks.line(f'M{x:.1f} {y:.1f}q1.3 -1.4 3.2 -1',
                       r.choice(['#684744','#8f5a40','#ac7147','#c9904e']),r.uniform(2.6,4.4))
    return marks


EDITIONS = {
    'chloris-verte': ('The Green Hour','Chloris Verte',glade,13,'translate(-14 14) scale(1.03 .99)',
                      'translate(10 52) scale(.96 .94)','#608260','#81a77e',
                      'a firefly glade framed by wormwood and lemon balm'),
    'boheme-bleue': ('The Blue Harbor', 'Bohème Bleue', harbor, 24, 'translate(254 -13) scale(.88 .97)',
                    'translate(-248 89) scale(.98 .89)', '#52738e', '#537aa5',
                    'a harbor under a blue midnight sky, framed by Florence fennel umbels'),
    'crimson': ('The Crimson Garden', 'Crimson', garden, 51, 'translate(-65 11) scale(1.18 1.02)',
                'translate(98 177) scale(.84 .79)', '#7a4b58', '#a56b83',
                'hibiscus and rosehips blooming at dusk'),
    'detour': ('The Long Road', 'Detour', desert, 87, 'translate(-50 142) scale(.98 .86)',
               'translate(-32 199) scale(1.03 .76)', '#996043', '#ce955f',
               'a sunset over violet mesas and a winding road, with rosemary and curls of citrus peel'),
}


def tint(group, target, strength):
    goal=tuple(int(target[i:i+2],16) for i in (1,3,5))
    for e in group.iter():
        for name in ('stroke','fill'):
            color=e.get(name,'')
            if len(color)!=7 or not color.startswith('#'):
                continue
            original=tuple(int(color[i:i+2],16) for i in (1,3,5))
            value=sum(original)/3
            factor=strength*(.73 if value>166 else 1)
            mixed=[round(v*(1-factor)+t*factor) for v,t in zip(original,goal)]
            e.set(name,'#'+''.join(f'{v:02x}' for v in mixed))


def scale_times(durations, duration):
    cumulative=0
    previous=0
    total=sum(durations)
    scaled=[]
    for original in durations:
        cumulative+=original
        boundary=round(duration*cumulative/total)
        scaled.append(boundary-previous)
        previous=boundary
    return scaled


def fit_marks(brush, durations, start, limit, region, colors):
    if len(brush.paths)<len(durations):
        brush.flecks(len(durations)-len(brush.paths),region,colors,(1,3),(6,23))
    if len(brush.paths)!=len(durations):
        raise ValueError(f'{len(brush.paths)} strokes for {len(durations)} slots')
    for line,duration in zip(brush.paths,durations):
        line.set('data-start',str(start))
        line.set('data-duration',str(duration))
        start+=duration
    assert start==limit
    return brush.paths


COLA_IDS = {
    'chloris-verte': '26279001000398',
    'boheme-bleue': '26279001000409',
    'crimson': '26279001000412',
    'detour': '26279001000401',
}


def label_patch_bounds(path):
    coordinates = [float(value) for value in re.findall(r'-?\d+(?:\.\d+)?',path.get('d'))]
    tx,ty = [float(value) for value in re.findall(r'-?\d+(?:\.\d+)?',path.get('transform','translate(0,0)'))]
    xs,ys = coordinates[::2],coordinates[1::2]
    return min(xs)+tx,min(ys)+ty,max(xs)+tx,max(ys)+ty


def label_path_mask(defs, bounds, index, start, durations):
    x0,y0,x1,y1=bounds
    width,height=x1-x0,y1-y0
    mask_id=f'label-pigment-{index}'
    mask=element('mask',id=mask_id,maskUnits='userSpaceOnUse',x=f'{x0-3:.2f}',y=f'{y0-3:.2f}',
                 width=f'{width+6:.2f}',height=f'{height+6:.2f}',style='mask-type:alpha')
    horizontal = width >= height
    span = (height if horizontal else width) / len(durations)
    for i,duration in enumerate(durations):
        center = (y0 if horizontal else x0) + (i + .5) * span
        a,b = (x0-5,x1+5) if horizontal else (y0-5,y1+5)
        if i % 2:
            a,b=b,a
        bristles=5 if span>=8 else (3 if span>=4 else 1)
        row=element('g',data_start=start,data_duration=duration)
        lane=span/bristles
        for j in range(bristles):
            offset=(j-(bristles-1)/2)*lane
            cross=center+offset
            bend=min(.9,lane*.4)*sin(index*.71+i*.53+j*.82)
            middle=(a+b)/2
            route=(f'M{a:.2f} {cross:.2f}Q{middle:.2f} {cross+bend:.2f} {b:.2f} {cross:.2f}'
                   if horizontal else
                   f'M{cross:.2f} {a:.2f}Q{cross+bend:.2f} {middle:.2f} {cross:.2f} {b:.2f}')
            opacity=1 if bristles==1 else (.83,.99,.91,1,.85)[j]
            row.append(element('path',d=route,stroke_width=f'{lane+1.3:.2f}',pathLength=1,
                               opacity=opacity,style=f'--lag:{.007+(j*7%11)*.0024:.4f}',
                               **{'class':'bristle'}))
        mask.append(row)
        start+=duration
    defs.append(mask)
    return mask_id


LIQUID = {
    'chloris-verte': (393, ('#c5c97a','#abaf5d','#bcbd68'), .36),
    'boheme-bleue': (402, ('#e5e4c2','#cad6c8','#d3dfc8'), .22),
    'crimson': (399, ('#cf7c80','#b65e70','#c57782'), .40),
    'detour': (387, ('#e3ae62','#c98e49','#dca257'), .42),
}


def paint_liquid(bottle, defs, slug):
    level,colors,opacity=LIQUID[slug]
    body=next(layer for layer in bottle if layer.get('clip-path')=='url(#bottle)'
              and layer.get('aria-label') is None)
    detail=list(body)
    count=23

    def outside_neck(mark):
        if mark.get('class')!='detail-stroke':
            return False
        x,y=map(float,re.match(r'M(-?[\d.]+) (-?[\d.]+)',mark.get('d')).groups())
        return y<333 and (x<149 or x>234)

    replaced=[mark for mark in detail if outside_neck(mark)][:count]
    assert len(replaced)==count
    first_start=int(detail[0].get('data-start'))
    body[:]=[mark for mark in detail if mark not in replaced]

    boundary=element('clipPath',id='bottle-liquid-clip')
    boundary.append(element('path',d=f'M97 {level-4}Q195 {level+14} 286 {level-4}V755H97Z'))
    defs.append(boundary)
    fluid=element('g',clip_path='url(#bottle)',aria_label='Translucent absinthe in the bottle',opacity=opacity)
    paint=element('g',clip_path='url(#bottle-liquid-clip)')
    fluid.append(paint)
    for i, mark in enumerate(replaced):
        y=level+i*(747-level)/(count-1)
        a,b=(96,288) if i%2==0 else (288,96)
        d=f'M{a} {y-3:.2f}Q195 {y+13:.2f} {b} {y-3:.2f}'
        duration=int(mark.get('data-duration'))
        paint.append(element('path',d=d,stroke=colors[i%len(colors)],stroke_width=21,pathLength=1,
                             data_duration=duration,**{'class':'mark'}))
    bottle.insert(list(bottle).index(body),fluid)
    # Paint the liquid first, then the colored glass reflections with their
    # original durations, ending at the original contour-highlight boundary.
    scheduled=[*paint,*body]
    cursor=first_start
    for mark in scheduled:
        mark.set('data-start',str(cursor))
        cursor+=int(mark.get('data-duration'))
    surface=next(e for e in bottle if e.get('d','').startswith('M117 452'))
    surface.set('d',f'M116 {level-3}Q193 {level+12} 273 {level-3}')
    surface.set('stroke','#ddc873' if slug=='chloris-verte' else colors[2])
    surface.set('opacity','.85')
    glint=next(e for e in bottle if e.get('d','').startswith('M122.2 429.8'))
    glint.set('d',f'M137 {level-1}Q152 {level+1} 169 {level+2}')
    glint.set('stroke','#f2e7c6')
    glint.set('stroke-width','1.7')
    glint.set('opacity','.90' if slug=='chloris-verte' else '.78')


def label_lighting(defs, patch, patch_index, width, ambient, slug):
    patch.set('data-paint-color',patch.get('fill'))
    color=patch.get('fill').lstrip('#')
    base=tuple(int(color[i:i+2],16) for i in (0,2,4))
    reflected=tuple(int(ambient[i:i+2],16) for i in (1,3,5))
    shift=float(re.findall(r'-?\d+(?:\.\d+)?',patch.get('transform','translate(0,0)'))[0])
    identity=f'label-light-{patch_index}'
    gradient=element('linearGradient',id=identity,gradientUnits='userSpaceOnUse',
                     x1=-shift,y1=0,x2=width-shift,y2=0)
    lit_center={'chloris-verte':.32,'boheme-bleue':.24,'crimson':.42,'detour':.66}[slug]
    for offset in (0,.15,.29,.43,.58,.72,.86,1):
        falloff=max(0,1-abs(offset-lit_center)/.71)
        multiplier=.67+.38*falloff
        mix=.058+.27*(1-falloff)**1.4
        rgb=[max(0,min(255,round(multiplier*(a*(1-mix)+b*mix)))) for a,b in zip(base,reflected)]
        gradient.append(element('stop',offset=offset,stop_color='#'+''.join(f'{value:02x}' for value in rgb)))
    defs.append(gradient)
    patch.set('fill',f'url(#{identity})')


def directional_light(bottle, glass):
    bottle_lights = [
        ('M150 356', 'M149 357Q132 370 126 389', '#fff0c6', 4.6, .96),
        ('M227 345', 'M231 353Q257 382 263 419L268 495', '#749284', 2.3, .32),
        ('M123 694', 'M126 699Q138 716 161 720', '#ebdcc0', 3, .84),
        ('M174 225', 'M173 238Q174 247 174 259', '#e9efcf', 3.1, .83),
        ('M211 222', 'M212 237L211 307', '#8ba79b', 1.75, .40),
        ('M119.4 573.6', 'M138 425Q148 421 163 421', '#f2e3b6', 2.8, .80),
        ('M203.9 725.4', 'M125 690L129 700', '#f1e0bd', 2.0, .88),
    ]
    glass_lights = [
        ('M373 653', 'M373 661Q377 700 369 725M322 758Q342 769 364 769', '#e0d5a6', 2.2, .68),
        ('M304 509Q376 478', 'M307 509Q322 502 349 498', '#fff1c9', 4.1, .99),
        ('M306 557', 'M311 557Q342 547 391 548', '#ece4b5', 2.8, .80),
        ('M311 519', 'M317 538Q321 553 326 566', '#fce9b7', 3.2, .83),
        ('M452 516', 'M437 563Q430 581 424 592', '#91aa92', 2.1, .27),
        ('M433 532', 'M432 539Q428 562 424 576', '#a7b49b', 1.7, .48),
        ('M292 522', 'M293 523L329 512', '#fff1c2', 3.2, .96),
        ('M302 527', 'M345 515Q377 507 406 502', '#b9b18d', 1.9, .54),
    ]
    for group, lights in ((bottle,bottle_lights),(glass,glass_lights)):
        for prefix,shape,color,width,opacity in lights:
            mark=next(e for e in group if e.get('class') and e.get('d','').startswith(prefix))
            mark.attrib.update({'d':shape,'stroke':color,'stroke-width':str(width),'opacity':str(opacity)})


def paint_label(bottle, defs, slug, label, ambient):
    trace=ET.parse(HERE/'labels'/'vector'/f'{slug}.svg').getroot()
    paths=trace.findall(f'{{{SVG}}}path')
    die_cut=named(trace,'label-die-cut')
    defs.append(die_cut)
    children=list(bottle)
    first=next(i for i,e in enumerate(children) if e.get('mask')=='url(#detail-paint-3)')
    last=next(i for i,e in enumerate(children) if e.get('mask')=='url(#detail-paint-4)')
    old_masks=[named(defs,name) for name in ('detail-paint-3','detail-paint-4')]
    timeline=sorted((int(e.get('data-start')),int(e.get('data-duration')))
                    for stage in [*children[first:last+1],*old_masks]
                    for e in stage.iter() if e.get('data-start') is not None)
    assert all(t+d==u for (t,d),(u,_) in zip(timeline,timeline[1:]))
    for mask in old_masks:
        defs.remove(mask)

    label_area=element('g',clip_path='url(#bottle)',aria_label=f'{label} bottle label',
                       data_source=f'https://www.ttbonline.gov/colasonline/viewColaDetails.do?action=publicFormDisplay&ttbid={COLA_IDS[slug]}')
    width,height=float(trace.get('width')),float(trace.get('height'))
    art=element('g',id='bottle-label',clip_path='url(#label-die-cut)',
                transform=f'translate(111 439) scale({164/width:.6f} {278/height:.6f})')
    # Let the die cut recede at the bottle's turning edges. The central printed
    # field stays opaque so the lettering remains legible.
    veil=element('linearGradient',id='label-edge-light')
    left,right={'chloris-verte':(.67,.41),'boheme-bleue':(.74,.38),
                'crimson':(.49,.64),'detour':(.37,.73)}[slug]
    for offset,opacity in [(0,left),(.055,.90),(.12,1),(.88,1),(.95,.86),(1,right)]:
        veil.append(element('stop',offset=offset,stop_color='#fff',stop_opacity=opacity))
    edge_mask=element('mask',id='label-edge-opacity',maskUnits='userSpaceOnUse',
                      x=0,y=0,width=width,height=height,style='mask-type:alpha')
    edge_mask.append(element('rect',width=width,height=height,fill='url(#label-edge-light)'))
    defs.extend((veil,edge_mask))
    art.set('mask','url(#label-edge-opacity)')
    label_area.append(art)
    bounds=[label_patch_bounds(path) for path in paths]
    areas=[(x1-x0)*(y1-y0) for x0,y0,x1,y1 in bounds]
    passes=[1]*len(paths)
    # Use extra passes to lay down wider shapes in separate strips.
    for _ in range(len(timeline)-len(paths)):
        i=max(range(len(paths)),key=lambda i:areas[i]/passes[i]**2)
        passes[i]+=1
    cursor=0
    for index,(patch,box,count) in enumerate(zip(paths,bounds,passes)):
        start=timeline[cursor][0]
        durations=[duration for _,duration in timeline[cursor:cursor+count]]
        mask=label_path_mask(defs,box,index,start,durations)
        label_lighting(defs,patch,index,width,ambient,slug)
        brush=element('g',mask=f'url(#{mask})')
        brush.append(patch)
        art.append(brush)
        cursor+=count
    assert cursor==len(timeline)
    bottle[first:last+1]=[label_area]
    return 164/width,278/height


def finish_still_life(slug, bottle_transform, glass_transform, durations, limit):
    finish=element('g',aria_label='Final reflections and light')
    light={
        'chloris-verte': ('#ead6a5','#aac782','#738e6e'),
        'boheme-bleue': ('#f5ddb2','#abc9d6','#647da3'),
        'crimson': ('#f6d2ab','#dba398','#876777'),
        'detour': ('#ffdaa1','#dbad7b','#a97e69'),
    }[slug]
    # Light catches one side of each form while the other edge stays in shadow.
    bottle_marks=[
        ('M167 219q-2 8 -2 15',1,2.4),
        ('M169 244q0 15 1 26',0,2.2),
        ('M172 283q0 12 -2 24',1,2.8),
        ('M165 319q-4 10 -12 19',0,2.2),
        ('M141 363q-9 10 -13 20',1,2.6),
        ('M121 395q-3 14 -4 23',2,2.1),
        ('M113 679q-1 18 7 27',1,2.6),
        ('M122 711q10 9 28 13',0,2.5),
        ('M155 725q13 4 27 3',1,2),
        ('M224 727q17 0 29 -6',2,2.8),
    ]
    glass_marks=[
        ('M318 515q14 -6 25 -7',0,2.2),
        ('M354 505q13 -4 27 -3',1,2.5),
        ('M329 544q3 12 8 21',0,2.4),
        ('M343 576q6 14 13 24',1,2.4),
        ('M360 608q8 10 15 15',0,2),
        ('M381 641q5 6 9 6',2,2.3),
        ('M378 674q-1 15 -2 25',1,2),
        ('M369 720q-3 8 -10 13',0,2.6),
        ('M331 750q13 5 29 6',1,2.4),
        ('M369 759q15 1 25 -2',0,2),
    ]
    start=limit-sum(durations)
    durations_iter=iter(durations)
    for transform, paths in ((bottle_transform,bottle_marks),(glass_transform,glass_marks)):
        group=element('g',transform=transform)
        if paths is bottle_marks:
            group.set('clip-path','url(#bottle)')
        for path,pigment,width in paths:
            duration=next(durations_iter)
            group.append(element('path',d=path,stroke=light[pigment],stroke_width=width,
                                 opacity='.69' if pigment else '.88',pathLength=1,
                                 data_start=start,data_duration=duration,**{'class':'mark'}))
            start+=duration
        finish.append(group)
    assert start==limit
    return finish


def painted_reflections(slug, bottle_transform, glass_transform, label_scale, start, seed):
    """Build broken reflections with the colors of each room and its light source."""
    r=Random(seed+222)
    warm,light,shade,ambient={
        'chloris-verte': ('#d4bb77','#b7ceb0','#344a44','#7b995b'),
        'boheme-bleue': ('#e7c38e','#aac5dd','#3d4b6c','#7592b5'),
        'crimson': ('#eebc9c','#d5a591','#563746','#9a676e'),
        'detour': ('#ffd28c','#e6ac8b','#594664','#b28280'),
    }[slug]
    finish=element('g',aria_label='Reflected light on glass and label')
    bottle=element('g',transform=bottle_transform,clip_path='url(#bottle)')
    label=element('g',transform=bottle_transform,clip_path='url(#bottle)')
    sx,sy=label_scale
    label_frame=element('g',transform=f'translate(111 439) scale({sx} {sy})',
                        clip_path='url(#label-die-cut)')
    bowl=element('g',transform=glass_transform,clip_path='url(#bowl)')
    finish.extend((bottle,label,bowl))
    label.append(label_frame)
    # Clip in the same coordinates as the actual die cut while drawing in bottle units.
    label_marks=element('g',transform=f'scale({1/sx} {1/sy}) translate(-111 -439)')
    label_frame.append(label_marks)

    def mark(group,x,y,dx,dy,pigment,width,opacity):
        nonlocal start
        bend=r.uniform(-.24,.24)
        d=(f'M{x:.1f} {y:.1f}q{dx*.52-dy*bend:.1f} {dy*.52+dx*bend:.1f} {dx:.1f} {dy:.1f}')
        duration=310+r.randrange(120)
        group.append(element('path',d=d,stroke=pigment,stroke_width=f'{width:.2f}',
                             opacity=f'{opacity:.2f}',pathLength=1,data_start=start,
                             data_duration=duration,**{'class':'mark'}))
        start+=duration

    # Near and far sides of the shoulder turn in opposite values, with a clear center.
    for i in range(31):
        side=i%2
        t=r.random()
        y=211+204*t
        x=166-49*max(0,t-.48)/.52 if not side else 217+49*max(0,t-.50)/.50
        mark(bottle,x+r.uniform(-5,10),y,r.uniform(-7,5),r.uniform(7,27),
             r.choice((shade,shade,ambient) if side else (ambient,light,warm)),
             r.uniform(3.8,7.8),r.uniform(.23,.52))
    # A cool edge crosses the label from shoulder to heel, with small amber countermarks.
    for i in range(19):
        side=i%3
        x=r.uniform(112,131) if side==0 else r.uniform(264,280)
        y=r.uniform(421,717)
        mark(bottle,x,y,r.uniform(-4,4),r.uniform(7,26),r.choice((shade,ambient,warm)),
             r.uniform(3,7.8),r.uniform(.21,.43))
    for i in range(28):
        side=i%4
        x=r.uniform(122,154) if side==0 else r.uniform(224,269) if side==1 else r.uniform(143,248)
        y=r.uniform(444,705)
        mark(label_marks,x,y,r.uniform(4,11),r.uniform(5,16),
             r.choice((shade,ambient) if side<2 else (warm,ambient,light)),
             r.uniform(1.2,3.4),r.uniform(.11,.29))
    # Curved deposits build the cool wall and the warm liquid as distinct planes.
    for side,pigment in [(-1,warm),(1,shade),(-1,light),(1,ambient)]:
        for row in range(11):
            t=(row+r.uniform(.10,.8))/12
            y=531+t*111
            half=66*(1-t*.84)
            x=382+side*half*r.uniform(.60,.92)
            dx=-side*r.uniform(6,16)
            mark(bowl,x,y,dx,r.uniform(8,21),pigment,r.uniform(4.4,8.4),
                 r.uniform(.34,.58) if side<0 else r.uniform(.27,.48))
    for row in range(9):
        t=row/8
        y=549+t*66
        half=61-29*t
        for column in range(4):
            x=379-half+column*(half*.43)+r.uniform(-3,3)
            current=r.choice((warm,light,ambient)) if column<2 else r.choice((shade,ambient,warm))
            mark(bowl,x,y,half*r.uniform(.29,.54),r.uniform(-2.6,3.4),current,
                 r.uniform(3.4,6.2),r.uniform(.24,.49))
    # Break the meniscus at the reflection instead of tracing a continuous outline.
    for x,y,dx,dy,pigment in [(320,550,19,-2,warm),(343,548,26,-1,light),
                              (372,547,18,1,warm),(404,549,18,3,ambient),(425,553,10,2,shade)]:
        mark(bowl,x,y,dx,dy,pigment,3.25,.76)
    return finish


# Each profile gives the rim, bowl, stem, and foot their own proportions. The
# original path coordinates also drive the bristle masks and the finishing marks.
GLASS_PROFILES = {
    'chloris-verte': ((509,506,1.10),(560,558,.98),(655,675,.90),(725,734,.91),(776,776,1.05)),
    'boheme-bleue': ((509,530,1.23),(560,563,1.25),(655,622,1.10),(725,720,1.02),(776,776,1.09)),
    'crimson': ((509,491,.76),(560,552,.94),(655,658,.88),(725,729,.77),(776,776,.80)),
    'detour': ((509,545,1.04),(560,598,1.17),(655,691,1.20),(725,735,1.08),(776,776,1.21)),
}


def profile_point(x, y, profile):
    y0,top,scale=profile[0]
    center=381
    if y<=y0:
        return center+(x-center)*scale,y+top-y0
    for (y0,a,s),(y1,b,t) in zip(profile,profile[1:]):
        if y<=y1:
            weight=(y-y0)/(y1-y0)
            return center+(x-center)*(s+(t-s)*weight),a+(b-a)*weight
    y0,base,scale=profile[-1]
    return center+(x-center)*scale,y+base-y0


def remap_glass_paths(group, profile):
    arity={'M':2,'L':2,'H':1,'V':1,'Q':4,'C':6}
    for path in group.iter(f'{{{SVG}}}path'):
        if 'd' not in path.attrib:
            continue
        tokens=re.findall(r'[a-zA-Z]|[-+]?(?:\d*\.\d+|\d+)',path.get('d'))
        route=[]
        command=None
        x=y=0
        anchor=(0,0)
        index=0
        while index<len(tokens):
            if tokens[index].isalpha():
                command=tokens[index]
                index+=1
                if command.upper()=='Z':
                    route.append('Z')
                    x,y=anchor
                    continue
            kind=command.upper()
            count=arity[kind]
            values=list(map(float,tokens[index:index+count]))
            index+=count
            relative=command.islower()
            if kind=='H':
                pairs=[(values[0]+x if relative else values[0],y)]
                kind='L'
            elif kind=='V':
                pairs=[(x,values[0]+y if relative else values[0])]
                kind='L'
            else:
                pairs=list(zip(values[::2],values[1::2]))
                if relative:
                    pairs=[(u+x,v+y) for u,v in pairs]
            x,y=pairs[-1]
            if kind=='M':
                anchor=(x,y)
                command='l' if relative else 'L'
            route.append(kind+' '.join(f'{u:.2f} {v:.2f}'
                                       for u,v in (profile_point(*p,profile) for p in pairs)))
        path.set('d',''.join(route))


def finish_glass_profile(slug, defs, glass, finish, reflections):
    profile=GLASS_PROFILES[slug]
    for group in (glass,finish[-1],reflections[-1]):
        remap_glass_paths(group,profile)
    for name in ('bowl','foot','detail-paint-5','detail-paint-6','detail-paint-8',
                 'detail-paint-9','detail-paint-10'):
        remap_glass_paths(named(defs,name),profile)


def scene(source, slug, config):
    title,label,background,seed,bottle_transform,glass_transform,bottle_color,glass_color,description=config
    root=deepcopy(source)
    art=named(root,'still')
    children=list(art)
    bottle_start=next(i for i,e in enumerate(children) if e.get('aria-label')=='Bottle underpainting')
    glass_start=next(i for i,e in enumerate(children) if e.get('mask')=='url(#detail-paint-5)')
    herbs_start=next(i for i,e in enumerate(children) if e.get('d','').startswith('M73 896q'))
    first_detail=int(named(root,'bottle-underpaint-1')[0].get('data-start'))
    first_herb=int(children[herbs_start].get('data-start'))
    schedule=sorted((int(e.get('data-start')),int(e.get('data-duration')))
                    for e in root.iter() if e.get('data-start') is not None)
    end=sum(d for _,d in schedule)
    defs=root.find(f'{{{SVG}}}defs')
    for e in list(defs):
        if e.get('id','').startswith(('brush-','table-bristles-')) or e.get('id')=='table':
            defs.remove(e)

    backdrop=element('g',aria_label='Painted landscape')
    brush=Brush(seed)
    background(brush)
    floor_finishes = {
        'chloris-verte': ([(183,749,91),(378,788,65)], '#283f48', ['#87906a','#99a078']),
        'boheme-bleue': ([(336,708,75),(115,779,70)], '#242947', ['#648498','#81929a']),
        'crimson': ([(166,766,102),(412,795,61)], '#422940', ['#a06c71','#876372']),
        'detour': ([(135,778,90),(358,790,66)], '#5e4054', ['#be926d','#c69d73']),
    }
    centers, shadow, highlights = floor_finishes[slug]
    durations = [d for t,d in schedule if t<first_detail]
    # The source used 144 marks for its coarse ground. The other slots still
    # belong to the scene's structural strokes, floor marks, and contact shadows.
    old_ground_slots=144
    detail_durations=durations[old_ground_slots:]
    patch_time=round(first_detail*.47)
    patch_count=brush.underpaint_count
    ground_strokes_added=patch_count-old_ground_slots
    brush.flecks(len(detail_durations)-(len(brush.paths)-patch_count)-12,
                 (0,693,498,956),highlights,(1,3),(6,23))
    before_hatching=len(brush.paths)
    landscape_hatching(slug,brush)
    for path,color,width in coverage_strokes(slug):
        brush.line(path,color,width)
        brush.paths[-1].set('data-paint-film','solid')
    added_strokes=len(brush.paths)-before_hatching
    durations=(scale_times([410]*patch_count,patch_time) +
               scale_times(detail_durations+[410]*added_strokes,first_detail-patch_time))
    contact_shadows(brush,centers,shadow,highlights[0])
    paths = fit_marks(brush,durations,0,first_detail,(0,0,0,0),highlights)
    bristle_masks(defs,paths)
    backdrop.extend(paths)
    bottle=element('g',transform=bottle_transform,aria_label=f'{label} bottle')
    bottle_layers = children[bottle_start:glass_start]
    bottle.extend(bottle_layers)
    cork = next(i for i,e in enumerate(bottle_layers) if e.get('mask')=='url(#detail-paint-2)')
    for layer in bottle_layers[cork:]:
        tint(layer,bottle_color,.40)
    glass=element('g',transform=glass_transform,aria_label='Absinthe glass and spoon')
    glass.extend(children[glass_start:herbs_start])
    tint(glass,glass_color,.51)
    garnish=element('g',aria_label='Foreground garnish')
    garnish_brush=Brush(seed+103)
    last_durations=[d for t,d in schedule if t>=first_herb]
    final_durations=last_durations[-20:]
    garnish_durations=last_durations[:-20]
    foreground(garnish_brush,slug,len(garnish_durations))
    garnish_end=end-sum(final_durations)
    garnish.extend(fit_marks(garnish_brush,garnish_durations,first_herb,garnish_end,(0,0,0,0),['#ffffff']))
    finish=finish_still_life(slug,bottle_transform,glass_transform,final_durations,end)

    children[0].set('data-canvas-ground','')
    children[-1].set('opacity','.56')
    art[:]=[children[0],backdrop,bottle,glass,garnish,finish,children[-1]]
    named(root,'title').text=title
    named(root,'desc').text=f'A Van Gogh–inspired painting for Nowhere’s End {label}, with {description}.'
    paint_liquid(bottle,defs,slug)
    directional_light(bottle,glass)
    label_scale=paint_label(bottle,defs,slug,label,bottle_color)
    reflections=painted_reflections(slug,bottle_transform,glass_transform,label_scale,end,seed)
    finish_glass_profile(slug,defs,glass,finish,reflections)
    art.insert(len(art)-1,reflections)
    ornaments=accent_still_life(slug,seed)
    ornaments_start=max(int(e.get('data-start'))+int(e.get('data-duration'))
                        for e in reflections.iter() if e.get('data-start') is not None)
    ornaments_duration=[350]*len(ornaments.paths)
    ornament_group=element('g',aria_label='Hand-painted still-life details')
    ornament_group.extend(fit_marks(ornaments,ornaments_duration,ornaments_start,
                                    ornaments_start+sum(ornaments_duration),(0,0,0,0),[]))
    art.insert(len(art)-1,ornament_group)
    reflected_marks=sum(e.get('data-start') is not None for e in reflections.iter())
    assert sum(e.get('data-start') is not None for e in root.iter())==3500+ground_strokes_added+added_strokes+reflected_marks+len(ornaments.paths)
    result=ET.tostring(root,encoding='unicode').replace(' />','/>')
    (HERE/f'{slug}.svg').write_text(result+'\n')


if __name__=='__main__':
    source=ET.parse(HERE/'the-green-hour.svg').getroot()
    for slug,config in EDITIONS.items():
        scene(source,slug,config)
