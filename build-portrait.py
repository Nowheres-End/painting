"""Build the animated opening portrait from a local reference photograph."""
from argparse import ArgumentParser
import json
from math import atan2, cos, exp, hypot, pi, sin
from pathlib import Path
from random import Random
import re
from xml.etree import ElementTree as ET

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageOps

from canvas_coverage import coverage_strokes
from palette_order import palette_walk, value
from stroke_flow import trace_stroke, turn_toward

WIDTH, HEIGHT = 540, 960
GROUND_COLUMNS, GROUND_ROWS = 16, 80
GROUND_ROWS_PER_BLOCK = 8
GROUND_COLUMNS_PER_BLOCK = 4
PORTRAIT_STROKES = 7955
SVG = 'http://www.w3.org/2000/svg'
ET.register_namespace('', SVG)
LINEN = (196, 173, 131)


def node(tag, **attrs):
    return ET.Element(f'{{{SVG}}}{tag}', {key.replace('_', '-'): str(value) for key, value in attrs.items()})


def reference(path):
    image = ImageOps.exif_transpose(Image.open(path)).convert('RGB')
    # Remove the photographed print edge and retain both the lamp and the figure.
    image = image.crop((10, 10, image.width - 10, image.height - 13))
    middle = image.resize((WIDTH, 748), Image.Resampling.LANCZOS)
    sample = np.asarray(middle, dtype=np.float32)
    field = np.empty((HEIGHT, WIDTH, 3), dtype=np.float32)
    top = 91
    field[top:top + len(sample)] = sample
    for row in range(top):
        weight = (top - row) / top
        field[row] = sample[min(int(weight * 26),len(sample)-1)] * (1 - weight * .46) + np.array([37,43,47]) * weight * .46
    for row in range(top + len(sample), HEIGHT):
        weight = (row - top - len(sample)) / (HEIGHT - top - len(sample))
        field[row] = sample[-1 - int(weight * 23)] * (1 - weight * .38) + np.array([37,29,36]) * weight * .38
    value = field.mean(axis=2, keepdims=True)
    darkness = np.clip((122 - value) / 108, 0, 1)
    red = np.clip((field[:,:,0:1] - field[:,:,1:2]-10)/65,0,1)
    grade = value + (field-value)*1.46
    grade += darkness * (1-red*.68) * np.array([-12,7,37])
    yy,xx=np.mgrid[:HEIGHT,:WIDTH]
    lamplight=np.maximum(np.exp(-((xx-34)/122)**2-((yy-207)/163)**2),
                         np.exp(-((xx-498)/151)**2-((yy-285)/213)**2))[...,None]
    # Keep complementary masses coherent through the darkest values.
    cool=darkness*(1-red)**1.4*(1-.45*lamplight)
    cobalt=np.clip((yy-282)/280,0,1)[...,None]
    grade += cool*(np.array([-13,10,24])+cobalt*np.array([0,-3,5]))
    warm=np.clip((value-84)/103,0,1)*(.42+.58*lamplight)
    grade += warm*np.array([37,18,-14])
    grade += red*np.clip((value-53)/82,0,1)*np.array([17,0,7])
    return Image.fromarray(np.uint8(np.clip(grade,0,255)))


class BrushStudy:
    def __init__(self, source):
        self.photo = source
        self.random = Random(8121)
        self.surface = Image.new('RGB', (WIDTH,HEIGHT), LINEN)
        self.composite = ImageDraw.Draw(self.surface)
        self.paths = []
        self.layers = []
        self.foreground = Image.new('L', (WIDTH, HEIGHT))
        mask = ImageDraw.Draw(self.foreground)
        # Silhouettes traced in the portrait's coordinates: keeper, table, fountain and bottles.
        mask.polygon([(333,239),(339,214),(338,194),(364,180),(390,178),(403,190),(410,211),(429,253),(424,278),
                      (420,312),(436,331),(467,345),(487,375),(502,422),(509,469),
                      (497,500),(467,527),(461,HEIGHT),(303,HEIGHT),(310,655),
                      (253,655),(258,618),(270,608),(278,550),(288,493),(300,425),
                      (314,371),(330,352),(344,329),(347,299),(333,287)], fill=255)
        mask.polygon([(42,630),(43,585),(50,581),(51,550),(45,519),(53,491),(70,480),
                      (74,451),(87,443),(94,474),(114,486),(121,512),(115,554),
                      (127,578),(130,598),(141,593),(143,552),(148,512),(248,512),
                      (256,550),(258,605),(282,625),(321,645),(311,HEIGHT),
                      (16,HEIGHT),(15,655)], fill=255)

    def backdrop(self):
        # Extend the adjacent curtain and cabinet tones behind the foreground silhouettes.
        source = np.asarray(self.photo)
        columns = np.arange(WIDTH)
        curtain = source[:, np.clip(510 + (510 - columns) % 23, 0, WIDTH - 1)]
        cabinet = source[:, 116 + columns % 140]
        blend = np.clip((columns - 245) / 92, 0, 1)[None, :, None]
        backing = Image.fromarray(np.uint8(cabinet * (1 - blend) + curtain * blend))
        backing = backing.filter(ImageFilter.GaussianBlur(16))
        return Image.composite(backing, self.photo, self.foreground.filter(ImageFilter.MaxFilter(31)).filter(ImageFilter.GaussianBlur(5)))

    @staticmethod
    def sample(field, x, y):
        return field[max(0,min(HEIGHT-1,round(y))),max(0,min(WIDTH-1,round(x)))]

    @staticmethod
    def subject(x,y):
        # Spend the finest marks on the face, his hand, and the glass and bottles.
        value = 1
        for cx,cy,rx,ry,weight in [(391,279,48,61,2.2),(417,498,47,41,1.25),
                                   (92,603,66,104,.75),(190,598,95,75,.55),
                                   (257,222,118,125,.12)]:
            value += weight * exp(-((x-cx)/rx)**2-((y-cy)/ry)**2)
        return value

    @staticmethod
    def material_direction(x, y):
        if 365 < x < 423 and 251 < y < 318:
            return atan2((y-281)*.75,x-381)+pi/2
        if x > 327 and y > 413:
            # Waistcoat, sleeve and trousers descend with the weight of the figure.
            return pi*.44 + .23*sin(x/51+y/119)
        if x < 306 and y > 672:
            # The velvet apron drapes in arcs from the edge of the table.
            return atan2(y-676,max(26,x-130)) - .34
        if 74 < x < 294 and 290 < y < 545:
            # Shelves carry horizontal light, while the taller bottle bay stands upright.
            return 0 if abs(y-398)<11 or abs(y-516)<10 else pi*.47
        if x < 126 and y < 287:
            return atan2(y-208,x-44)+pi/2
        return .42*sin(x/102+y/145)+.37*cos(y/85)

    @staticmethod
    def sleeve_direction(x,y):
        # Trace the long axes of the two sleeves from the picture. The
        # outer sleeve turns inward toward the wrist just below the elbow.
        if 351 < y < 623:
            center=323-(y-351)*.168
            if abs(x-center)<24:
                return pi/2+.13+.12*sin((y-351)/107)
        if 343 < y < 519 and x>448:
            if y<458:
                return pi/2-.13-.17*sin((y-343)/89)
            fold=max(0,min(1,(y-458)/50))
            return pi/2-.21+fold*.98
        return None

    def edge_tangent(self, gray, x, y, radius):
        xx=xy=yy=0
        for oy in (-radius,0,radius):
            for ox in (-radius,0,radius):
                sx,sy=x+ox,y+oy
                gx=self.sample(gray,sx+1,sy)-self.sample(gray,sx-1,sy)
                gy=self.sample(gray,sx,sy+1)-self.sample(gray,sx,sy-1)
                xx+=gx*gx
                xy+=gx*gy
                yy+=gy*gy
        coherence=hypot(xx-yy,2*xy)/max(1,xx+yy)
        strength=max(0,min(1,(((xx+yy)/9)**.5-2)/12))
        return atan2(2*xy,xx-yy)/2+pi/2,coherence*strength

    def mark(self, x, y, radius, field, gray, coarse=False, mix=None):
        r = self.random
        gx = float(self.sample(gray,x+radius*.65,y))-float(self.sample(gray,x-radius*.65,y))
        gy = float(self.sample(gray,x,y+radius*.65))-float(self.sample(gray,x,y-radius*.65))
        edge = hypot(gx,gy)
        if coarse:
            # Match the broad stroke to the local slope of the ground.
            direction = .04*cos(x/91 + y/173) + r.uniform(-.06,.06)
            for lamp_x,lamp_y in [(37,207),(500,294)]:
                distance = hypot(x-lamp_x,y-lamp_y)
                if 9 < distance < 60:
                    tangent = (atan2(y-lamp_y,x-lamp_x)+pi) % pi - pi/2
                    direction += tangent*.44*(1-distance/74)
            if x > 443 and y < 440:
                direction += .16*sin(y/80+x/42)
            if radius != 16:
                direction += r.uniform(-.4,.4)
        elif 365 < x < 423 and 251 < y < 318:
            direction = self.material_direction(x,y) + r.uniform(-.24,.24)
        elif x > 322 and y > 347 and edge < 22:
            direction = self.material_direction(x,y) + r.uniform(-.20,.20)
        elif edge > 7:
            direction = atan2(gy,gx)+pi/2+r.uniform(-.22,.22)
        else:
            direction = self.material_direction(x,y)
        length=min(41.4, radius*r.uniform(2.4,3.65))
        if coarse:
            length=r.uniform(38,41.4) if radius == 16 else r.uniform(18,29)

        sleeve=None if coarse else self.sleeve_direction(x,y)
        if sleeve is not None:
            direction=sleeve

        def flow(px,py):
            if sleeve is not None:
                local=self.sleeve_direction(px,py)
                return sleeve if local is None else local,.9
            tangent,weight=self.edge_tangent(gray,px,py,max(1.5,radius*.24))
            return tangent,weight*(.5 if coarse else .9)

        heading=turn_toward(direction,*flow(x,y))
        points=trace_stroke(x,y,heading,length,flow)
        width=min(13.15, radius*r.uniform(1.35,2.02)) if coarse else radius*r.uniform(1.35,2.02)
        opacity=.91 if coarse else r.uniform(.88,1)
        pigment=self.sample(field,x,y)
        hue=r.uniform(-6,6) if coarse else r.uniform(-10,10)
        color=mix if mix is not None else tuple(round(max(0,min(255,float(v)+hue + bias)))
                                                for v,bias in zip(pigment,(3,0,-2)))
        if not coarse and mix is None and (
            (372 < x < 420 and 250 < y < 303) or
            (54 < x < 118 and 484 < y < 626) or
            (400 < x < 448 and 477 < y < 531)
        ):
            lamplight = max(0, min(1, (float(pigment.mean()) - 120) / 95))
            color = tuple(min(255, round(v + lamplight*bias)) for v,bias in zip(color,(21,11,0)))
        painted='M'+'L'.join(f'{px:.2f} {py:.2f}' for px,py in points)
        self.paths.append((painted,color,width,opacity))

        self.composite.line(points,fill=color,width=max(1,round(width)),joint='curve')
        if not coarse:
            for xx,yy in (points[0],points[-1]):
                half=width/2
                self.composite.ellipse((xx-half,yy-half,xx+half,yy+half),fill=color)

    def layer(self, radius, count, spacing, region=(0, 0, WIDTH, HEIGHT), foreground=False):
        blur = radius*.40
        field = np.asarray(self.photo.filter(ImageFilter.GaussianBlur(blur)),dtype=np.int16)
        gray = field[:,:,0]*.22 + field[:,:,1]*.66 + field[:,:,2]*.12
        current = np.asarray(self.surface,dtype=np.int16)
        error = np.abs(field-current).mean(axis=2)
        r = self.random
        choices=[]
        left,top,right,bottom=region
        for y0 in range(top,bottom,spacing):
            for x0 in range(left,right,spacing):
                x = min(right-1,x0+r.randrange(spacing))
                y = min(bottom-1,y0+r.randrange(spacing))
                if foreground and not self.foreground.getpixel((x, y)):
                    continue
                score = (error[y,x] + r.uniform(0,8))*self.subject(x,y)
                choices.append((score,x,y))
        chosen=sorted(choices,reverse=True)[:count]
        assert len(chosen)==count
        # Move through small contiguous areas before moving up to the next layer.
        chosen.sort(key=lambda item:(item[2]//76, item[1]//80, -item[0]))
        for _,x,y in chosen:
            self.mark(x,y,radius,field,gray)
        self.layers.append(len(self.paths))

    def fill_ground_gaps(self, left, top, field, gray):
        x0 = left * WIDTH // GROUND_COLUMNS
        y0 = top * HEIGHT // GROUND_ROWS
        x1 = (left + GROUND_COLUMNS_PER_BLOCK) * WIDTH // GROUND_COLUMNS
        y1 = (top + GROUND_ROWS_PER_BLOCK) * HEIGHT // GROUND_ROWS
        for _ in range(5):
            patch = np.asarray(self.surface.crop((x0, y0, x1, y1)))
            bare = np.uint8(np.all(patch == LINEN, axis=2)) * 255
            if not bare.any():
                break
            nearby = np.asarray(Image.fromarray(bare).filter(ImageFilter.BoxBlur(5)))
            y, x = np.unravel_index(np.argmax(nearby.astype(int) + bare.astype(int)), bare.shape)
            self.mark(x0 + x, y0 + y, 7, field, gray, coarse=True)

    def recover_turning_planes(self):
        # Cool cuts in the fountain separate solid glass, refraction, and light.
        marks=[
            ('M59 512q4 4 7 10','#938278',5.3),('M69 515q3 5 1 9','#a88d75',5.1),
            ('M88 510q0 6 -3 11','#856d73',4.8),('M99 515q2 8 -3 14','#aa886e',5.1),
            ('M60 534q4 9 6 13','#a68471',5.4),('M77 534q4 4 3 9','#b49b81',5.1),
            ('M91 544q-4 7 -1 14','#8e7974',5.8),('M67 552q5 6 9 9','#a28575',4.8),
            ('M84 567q-3 7 -1 13','#8a7370',5.9),('M73 572q5 6 9 7','#b79a7a',4.7),
            ('M95 560q4 -5 4 -9','#b9916c',4.7),('M65 549q1 4 5 7','#f3cb91',3.7),
            ('M84 524q5 -2 7 -5','#ffe0aa',3.5),('M85 549q4 -3 5 -8','#e6be8c',4),
            ('M73 596q1 5 4 8','#877071',5),('M81 608q3 6 4 9','#a08377',4.7),
            ('M66 628q9 4 15 4','#8c6253',5.8),('M84 628q10 1 16 -3','#f2c98c',3.7),
        ]
        # Break the trousers' repeating columns with lateral shifts at the knees.
        for x,y,side in [(335,710,1),(350,746,1),(352,783,1),(363,814,1),
                         (417,694,-1),(425,737,-1),(414,777,-1),(421,825,-1)]:
            for j in range(3):
                q=x+j*5*side
                yy=y+j*3
                dx=side*(12+j*2)
                marks.append((f'M{q} {yy}q{dx*.46:.1f} 6 {dx} 11',
                              ('#283652','#3d4b6a','#53607d')[j],5.8-j*.50))
        self.add_accents(marks,opacity=.77)

    def finish_focal_planes(self):
        # Reserve the clearest light-to-dark transitions for the sitter and the glass.
        accents=[
            ('M385 264q5 -4 12 -2','#8f4e3d',3.7),
            ('M387 268q5 -2 9 0','#593746',2.3),
            ('M403 266q4 -3 7 -1','#704142',2.5),
            ('M404 271q2 -1 4 0','#28233a',2.1),
            ('M395 272q3 3 3 6','#d77c51',2.8),
            ('M400 275q4 4 7 8','#f1ac72',3.4),
            ('M402 286q3 -2 7 -1','#764439',2.5),
            ('M381 278q4 -3 9 -2','#ed9a59',4.4),
            ('M383 285q5 1 9 4','#c56d4c',3.9),
            ('M393 291q5 -4 10 -2','#654239',3.2),
            ('M402 296q3 2 7 0','#935246',2.8),
            ('M395 305q2 6 4 10','#f1c18b',3.2),
            ('M402 312q2 -4 4 -8','#d7a97e',2.9),
            ('M404 494q6 -5 11 -5','#f4bf86',4.3),
            ('M414 490q7 -4 12 1','#f3ae78',4.8),
            ('M418 497q-4 4 -6 8','#ad624b',3.1),
            ('M425 497q-4 7 -6 11','#854e43',3.0),
            ('M432 500q-3 5 -6 9','#9d5945',3.4),
            ('M436 501q-2 6 -5 8','#e49764',3.4),
            ('M405 508q2 4 7 5','#f1bd7a',3.2),
            ('M414 518q6 -3 12 -1','#d39b54',3.4),
            ('M418 525q4 -2 8 0','#f0ba6f',3.1),
            ('M420 540q5 3 5 7','#c9904c',3.3),
            ('M55 502q9 -3 16 0','#ffdb9a',3.5),
            ('M84 502q10 1 18 1','#e9b77e',3.7),
            ('M60 520q-2 7 1 12','#b47c5b',4.0),
            ('M71 527q4 1 9 -1','#f4d49e',4.5),
            ('M79 543q4 4 11 2','#ffe2aa',4.2),
            ('M98 539q4 -3 7 -7','#866364',3.8),
            ('M92 564q-5 12 -11 16','#e6bd88',4.0),
            ('M72 582q5 6 10 8','#f4ce96',3.6),
            ('M78 603q4 4 5 9','#e2a974',3.6),
            ('M63 628q8 3 16 2','#f1c783',3.8),
            ('M86 625q8 3 15 0','#c28d61',3.8),
        ]
        for x,y,light,mid in [(153,519,'#e8ba71','#88633f'),(178,514,'#f4ca7c','#8c714f'),
                              (200,517,'#e1b76e','#646a50'),(215,514,'#dda672','#8f5041'),
                              (242,516,'#efd091','#7e7c53')]:
            accents.extend([
                (f'M{x-4} {y+15}q4 -2 8 -1',light,3.3),
                (f'M{x-6} {y+33}q-5 5 -6 10',light,3.8),
                (f'M{x+4} {y+38}q6 3 6 8',mid,3.7),
                (f'M{x-10} {y+51}q-1 6 -1 12',light,3.5),
                (f'M{x+6} {y+55}q1 6 1 12',mid,4.2),
            ])
        self.add_accents(accents,opacity=.91)

    def finish_subject(self):
        # Small accents tie the face, fountain, and glassware to the same lamplight.
        accents = [
            ('M353 251Q373 241 399 235','#8c685b',2.2),
            ('M354 224Q360 213 367 220Q374 230 363 236','#c39150',2.4),
            ('M375 217Q384 207 392 216Q400 226 389 230','#deb571',2),
            ('M378 266Q388 260 394 264','#e3a463',2.5),
            ('M396 269Q404 263 411 269','#6f423b',2.6),
            ('M401 273q4 -2 7 0','#372a35',1.9),
            ('M408 273q-1 9 5 11','#f6b477',2.1),
            ('M407 289q-7 -1 -10 5','#5c383a',2.4),
            ('M398 306q4 11 10 11','#e1bc8d',2.7),
            ('M385 283q-2 10 4 15','#ba795b',2.6),
            ('M353 287q-4 23 -13 38','#bf905c',3.1),
            ('M345 301q-3 17 -14 30','#875b4e',2.5),
            ('M413 312q6 15 16 22','#b78458',3),
            ('M329 357Q338 389 351 403','#c84f44',3.8),
            ('M426 351Q409 378 405 405','#c54842',3.6),
            ('M356 409Q370 438 378 465','#993544',3.7),
            ('M398 425Q383 461 387 487','#452e43',3.4),
            ('M351 518q-3 27 -16 45','#b64946',3.5),
            ('M392 526q12 19 26 28','#c24b45',3.2),
            ('M407 490q8 -8 17 -3','#f2b777',3.2),
            ('M425 487q8 -1 16 5','#dc955f',2.9),
            ('M432 495q-1 9 -6 13','#f3aa6b',2.3),
            ('M420 520q8 5 4 15','#cf9c57',2.8),
            ('M421 548q2 12 1 25','#cc9d60',2.6),
            ('M420 610q1 17 0 32','#b48757',2.1),
            ('M420 658q-1 17 -1 35','#a97953',1.8),
            ('M420 733q1 16 0 31','#a37f5d',1.4),
            ('M57 509q0 23 7 34','#f7c994',3.2),
            ('M57 544q6 33 22 43','#e3b582',2.6),
            ('M73 588q8 13 7 32','#f0ca94',2.7),
            ('M56 626q22 8 46 1','#e6bd86',3.2),
            ('M63 478q16 -9 33 -1','#efc095',2.5),
            ('M50 503q23 -9 57 -3','#f3ca92',2.3),
            ('M146 536q4 -8 7 -8l0 -13','#d7aa60',2.3),
            ('M168 553q2 -9 7 -12l0 -20','#f0c878',2.1),
            ('M199 550q2 -10 6 -14l0 -15','#e1b26b',2.1),
            ('M234 554q-1 -12 5 -18l0 -14','#e9b26a',2.3),
            ('M141 569q-3 20 0 41','#cfa766',2.2),
            ('M165 566q-4 21 -2 36','#c89c61',2.3),
            ('M226 568q-4 16 -3 37','#f0bd63',2.4),
            ('M100 651q17 2 35 0','#e6bc78',2.8),
            ('M149 655q28 2 52 -1','#d9a76c',2.5),
            ('M218 653q20 -2 38 -4','#d4a86d',2.5),
            ('M266 629q6 -12 15 -11','#eab075',3.1),
            ('M319 580q-11 20 -14 39','#322938',7.6),
            ('M302 620q-7 16 -8 35','#483441',6.4),
            ('M317 659q-2 22 2 42','#343546',7.7),
            ('M319 704q4 18 6 38','#4c4152',6.1),
            ('M328 744q3 23 10 39','#35384e',7),
            ('M337 786q7 19 10 35','#3d4055',6),
            ('M357 628q14 15 26 24','#293044',8.1),
            ('M381 651q6 15 3 34','#242c43',8.1),
            ('M384 689q-8 17 -9 34','#252e47',8.3),
            ('M375 728q-7 14 -6 33','#30364e',7.6),
            ('M368 771q-5 14 -5 34','#262e48',8),
            ('M410 640q-3 22 -1 37','#30334b',6.3),
            ('M409 684q3 17 0 37','#2b344a',7.2),
            ('M409 727q-4 22 -4 36','#36374c',6.3),
            ('M405 770q-5 21 -4 38','#31374e',7.9),
            ('M435 645q3 23 1 38','#4a3d4c',6.4),
            ('M436 692q0 24 -1 41','#403548',5.9),
            ('M437 742q-2 18 0 35','#3b3346',6.8),
            ('M30 679q23 5 44 10','#685048',6.2),
            ('M74 689q22 4 42 -5','#9c6d4f',6),
            ('M117 683q19 -6 33 -15','#ac7750',5.7),
            ('M47 716q21 17 40 20','#715044',6.8),
            ('M90 734q21 0 39 -11','#ba8552',5.7),
            ('M130 722q17 -11 30 -22','#9b6646',5.8),
            ('M170 702q15 19 35 21','#734052',6.2),
            ('M207 724q21 4 42 -10','#91454d',6.8),
            ('M248 712q16 -11 27 -24','#ab5651',5.7),
            ('M172 722q9 19 18 34','#ad654e',5.9),
            ('M188 755q10 17 17 30','#915448',5.7),
            ('M276 685q10 19 9 39','#873f49',6.5),
            ('M286 728q-2 20 -2 37','#783a46',6.8),
            ('M284 769q0 19 3 38','#713b46',5.7),
        ]
        self.add_accents(accents)

    def finish_room(self):
        # Warm shelf edges and cool recesses make the room legible behind the sitter.
        accents = [
            ('M56 283q27 -6 48 -5','#91644e',5.3),
            ('M105 277q33 0 61 -2','#ab7850',4.5),
            ('M170 276q33 -1 69 1','#886047',4.8),
            ('M242 278q20 1 39 3','#bd8a61',4.6),
            ('M277 286q-4 14 -4 29','#dcc094',3.1),
            ('M271 318q1 20 -1 37','#7b5351',4.7),
            ('M266 385q-1 20 0 39','#523f49',5.8),
            ('M264 452q-1 21 -1 43','#ac754e',3.2),
            ('M96 323q0 19 -1 38','#a87552',4.9),
            ('M96 365q2 19 1 36','#c28b54',3.7),
            ('M94 404q1 20 -1 42','#9c6448',4.2),
            ('M108 400q17 1 34 0','#ad7850',4.1),
            ('M143 400q18 -1 36 -2','#c09059',3.7),
            ('M181 400q20 0 39 1','#80594c',4.2),
            ('M220 400q18 0 39 -1','#966f55',3.8),
            ('M113 411q18 0 36 1','#211f34',6.5),
            ('M150 412q19 0 36 -1','#29263c',6),
            ('M198 413q23 -2 41 0','#22243b',6.4),
            ('M110 514q18 -1 35 -1','#b28556',4),
            ('M150 514q20 -1 37 -1','#8f624c',4.3),
            ('M190 513q22 0 40 -1','#ab774d',3.6),
            ('M231 513q16 -1 29 -3','#977052',3.8),
            ('M76 306q-6 16 -5 31','#d79658',3.8),
            ('M73 339q12 20 7 31','#a15e4b',4.5),
            ('M82 374q-6 16 -11 33','#db965b',4.4),
            ('M228 303q12 -1 22 9','#ae7750',3.5),
            ('M236 324q-14 11 -13 26','#8e7160',3.6),
            ('M228 353q13 3 22 17','#b18a5d',3.1),
            ('M29 185q-7 11 -8 25','#f7aa5e',5.5),
            ('M36 197q4 10 0 22','#ffe1a3',4.9),
            ('M37 224q-3 5 -10 8','#db9958',3.4),
            ('M22 245q8 1 18 -2','#ab7349',3.6),
            ('M496 276q-6 10 -4 16','#ffc97a',3.8),
            ('M498 284q5 7 1 13','#ffdf9d',3.4),
            ('M486 305q9 3 17 -1','#ba7b51',3.2),
        ]
        for shelf, bottles in [(328, (132, 149, 167)), (452, (130, 169, 225, 249))]:
            for x in bottles:
                accents.extend([
                    (f'M{x} {shelf-29}q-1 9 -1 19','#aa835d',2.2),
                    (f'M{x-4} {shelf+10}q-5 10 -3 22','#877954',3.2),
                    (f'M{x+3} {shelf+19}q3 8 1 16','#a88451',2.7),
                    (f'M{x-5} {shelf+37}q-1 12 1 16','#655749',2.6),
                ])
        self.add_accents(accents)

    def paint_lamplight(self):
        # A broken ochre halo follows the wall. Keep a few gold marks next to
        # blue-green shadow as the light falls away from each flame.
        r=Random(387)
        accents=[]
        for cx,cy,bias in [(34,207,-.22),(498,287,.34)]:
            for radius,count,pigments in [
                (24,11,('#f8c676','#ed9e56','#d98154')),
                (38,12,('#d79055','#c57652','#b06b52')),
                (54,13,('#a16354','#aa785c','#52656a')),
                (78,18,('#58666d','#425d68','#806357')),
            ]:
                for i in range(count):
                    angle=2*pi*(i+r.uniform(-.35,.35))/count+bias
                    spread=r.uniform(8,21)/radius
                    end=angle+spread
                    rx=radius*r.uniform(.88,1.13)
                    ry=rx*r.uniform(.76,1.04)
                    x,y=cx+rx*cos(angle),cy+ry*sin(angle)
                    ex,ey=cx+rx*cos(end),cy+ry*sin(end)
                    mid=(angle+end)/2
                    bx,by=cx+rx*cos(mid),cy+ry*sin(mid)
                    accents.append((f'M{x:.1f} {y:.1f}Q{bx:.1f} {by:.1f} {ex:.1f} {ey:.1f}',
                                    r.choice(pigments),r.uniform(4.6,7.8)))
        self.add_accents(accents,opacity=.69)

    def establish_lower_figure(self):
        # Join the blue shadows across the trouser legs. Short broad strokes
        # keep their edges soft while the spacing follows the folds.
        r=Random(634)
        accents=[]
        # Warm, mostly horizontal foreground shadows carry the figure's weight.
        for row in range(7):
            y=880+row*10
            for side in (0,1):
                x=(298 if not side else 438)+r.uniform(-8,7)
                reach=r.uniform(17,32)
                d=f'M{x:.1f} {y:.1f}q{reach*.52:.1f} -3 {reach:.1f} -1'
                floor_tone=('#473640','#523944','#543e45')[row%3]
                accents.append((d,floor_tone,r.uniform(7.2,9)))
        self.add_accents(accents,opacity=.66)
        accents=[]
        for side in (0,1):
            for row in range(20):
                y=632+row*15.6
                center=351+8*sin(row*.23) if not side else 418-5*sin(row*.24)
                for lane in range(5):
                    x=center+(lane-2)*9+r.uniform(-2,2)
                    if side:
                        tone=('#232c4d','#2f3b61','#414d76','#354066','#252d4b')[lane]
                    else:
                        tone=('#292f50','#35466a','#455785','#303b60','#222d4e')[lane]
                    if row>=14:
                        tone=('#272b47','#2a3655','#344266','#2b3858','#232947')[lane]
                    length=r.uniform(17,28)
                    lean=3.8*sin(row/3+lane*.30)+r.uniform(-2,2)
                    accents.append((f'M{x:.1f} {y+r.uniform(-4,4):.1f}q{lean*.31:.1f} '
                                    f'{length*.51:.1f} {lean:.1f} {length:.1f}',
                                    tone,r.uniform(7.5,9.1)))
        self.add_accents(accents,opacity=.75)

    def finish_fabrics(self):
        # Each fold carries a darker edge and a shorter colored edge facing the lamp.
        folds = [
            ((330,355),(331,387),(358,416),'#86404a','#bd5b53',4,5),
            ((338,366),(349,390),(365,426),'#8e3d47','#cc5b4c',4,4),
            ((352,416),(355,448),(372,476),'#642c40','#a64348',4,5),
            ((375,474),(371,504),(351,556),'#7c3747','#b34f50',4,5),
            ((442,342),(416,369),(411,408),'#803e48','#c4574a',4,5),
            ((418,398),(403,428),(390,457),'#692e40','#9f444b',4,5),
            ((401,504),(406,537),(431,551),'#743647','#ac514c',4,5),
            ((322,634),(317,698),(335,758),'#2b3048','#495071',5,7),
            ((334,717),(339,764),(349,812),'#34354e','#515272',4,6),
            ((366,619),(393,653),(372,727),'#242a42','#444969',5,6),
            ((378,717),(367,759),(361,813),'#292d47','#464e71',5,6),
            ((410,626),(409,693),(406,751),'#292e47','#474963',5,6),
            ((434,652),(444,729),(432,806),'#2e3046','#504966',4,7),
            ((34,676),(80,719),(143,680),'#573842','#ab7958',4,6),
            ((35,709),(87,766),(148,709),'#513543','#937052',4,6),
            ((49,748),(87,798),(125,766),'#523644','#9c724f',4,5),
            ((161,675),(198,733),(266,684),'#633649','#ad6355',4,6),
            ((164,701),(182,735),(211,787),'#743947','#b07155',4,6),
            ((272,681),(291,728),(282,806),'#683648','#a45b53',5,6),
        ]
        r=self.random

        def point(points,t):
            weights=((1-t)**2,2*t*(1-t),t*t)
            return tuple(sum(p[i]*w for p,w in zip(points,weights)) for i in (0,1))

        accents=[]
        for a,b,c,shadow,light,lanes,rows in folds:
            points=(a,b,c)
            for lane in range(lanes):
                for row in range(rows):
                    t=max(0,(row+r.uniform(-.27,.42))/rows)
                    s=min(1,t+r.uniform(.38,.85)/rows)
                    x0,y0=point(points,t)
                    x1,y1=point(points,s)
                    dx,dy=x1-x0,y1-y0
                    normal=max(1,hypot(dx,dy))
                    shift=(lane-(lanes-1)/2)*4.4+r.uniform(-2.65,2.65)
                    x0-=dy/normal*shift
                    y0+=dx/normal*shift
                    bend=r.uniform(-.14,.14)
                    d=(f'M{x0:.1f} {y0:.1f}q{dx*.5-dy*bend:.1f} {dy*.5+dx*bend:.1f} '
                       f'{dx:.1f} {dy:.1f}')
                    pigment=light if (lane==1 and row%3!=0) or (lane==0 and row%4==2) else shadow
                    accents.append((d,pigment,r.uniform(4.5,7.3)))
        self.add_accents(accents,opacity=.70)

    def add_accents(self, accents, opacity=.87):
        for path,pigment,width in accents:
            # A fine contour gets a single loaded touch at its center rather than
            # a drawn thread. Short facial accents and broad shadow marks stay intact.
            if width <= 4.5:
                path,width=self.load_contour(path,width)
            color=tuple(int(pigment[i:i+2],16) for i in (1,3,5))
            self.paths.append((path,color,width,opacity))
        self.layers.append(len(self.paths))

    @staticmethod
    def load_contour(path, width):
        curve=re.fullmatch(r'M([\d.]+) ([\d.]+)([qQ])(-?[\d.]+) (-?[\d.]+) (-?[\d.]+) (-?[\d.]+)(.*)',path)
        if curve is None:
            return path,width
        ax,ay,command,bx,by,cx,cy,tail=curve.groups()
        ax,ay,bx,by,cx,cy=map(float,(ax,ay,bx,by,cx,cy))
        if command=='q':
            bx,by,cx,cy=bx+ax,by+ay,cx+ax,cy+ay
        distance=hypot(cx-ax,cy-ay)
        if distance<=17 and not tail:
            return path,width
        if distance<1:
            return path,width
        x=(ax+2*bx+cx)/4
        y=(ay+2*by+cy)/4
        half=min(6.9,max(3.5,distance*.24))
        dx=(cx-ax)*half/distance
        dy=(cy-ay)*half/distance
        dab=f'M{x-dx:.1f} {y-dy:.1f}Q{x-dy*.18:.1f} {y+dx*.18:.1f} {x+dx:.1f} {y+dy:.1f}'
        return dab,max(4.8,width*1.21)

    def touch_up_exposed_linen(self):
        # Local paint matches for exposed seams in the rendered portrait.
        path=Path(__file__).with_name('portrait-ground-touchups.json')
        strokes=json.loads(path.read_text())
        accents=[(f'M{x0} {y0}L{x1} {y1}',color,width)
                 for x0,y0,x1,y1,width,color in strokes]
        self.add_accents(accents,opacity=.96)

    @staticmethod
    def opening_touchups():
        # Match the exposed spots in the rendered first coat, keyed to the
        # block that paints that part of the canvas.
        path=Path(__file__).with_name('portrait-opening-touchups.json')
        touches=json.loads(path.read_text())
        blocks={}
        for x0,y0,x1,y1,width,color in touches:
            column=min(GROUND_COLUMNS-1,max(0,int((x0+x1)*GROUND_COLUMNS/(2*WIDTH))))
            row=min(GROUND_ROWS-1,max(0,int((y0+y1)*GROUND_ROWS/(2*HEIGHT))))
            key=(column//GROUND_COLUMNS_PER_BLOCK*GROUND_COLUMNS_PER_BLOCK,
                 row//GROUND_ROWS_PER_BLOCK*GROUND_ROWS_PER_BLOCK)
            pigment=tuple(int(color[i:i+2],16) for i in (1,3,5))
            blocks.setdefault(key,[]).append((f'M{x0} {y0}L{x1} {y1}',pigment,width,.99))
        return blocks,len(touches)

    def paint(self):
        portrait = self.photo
        self.photo = self.backdrop()
        source=np.asarray(self.photo.filter(ImageFilter.GaussianBlur(14)),dtype=np.int16)
        gray=source[:,:,0]*.22+source[:,:,1]*.66+source[:,:,2]*.12
        opening_repairs,opening_repair_count=self.opening_touchups()
        self.opening_repair_indices=set()
        for top in range(0, GROUND_ROWS, GROUND_ROWS_PER_BLOCK):
            blocks = range(0, GROUND_COLUMNS, GROUND_COLUMNS_PER_BLOCK)
            if top // GROUND_ROWS_PER_BLOCK % 2:
                blocks = reversed(blocks)
            for left in blocks:
                grid = [
                    ((column + .5) * WIDTH / GROUND_COLUMNS
                     + 5*sin(row*2.4 + column*.48) + self.random.uniform(-3, 3),
                     (row + .5) * HEIGHT / GROUND_ROWS
                     + 3*sin(column/2.7 + row/13) + self.random.uniform(-2.2, 2.2))
                    for row in range(top, top + GROUND_ROWS_PER_BLOCK)
                    for column in range(left, left + GROUND_COLUMNS_PER_BLOCK)
                ]
                pixels = np.uint8([[self.sample(source, x, y) for x, y in grid]])
                palette = np.asarray(Image.fromarray(pixels).quantize(colors=4).convert('RGB'))[0]
                mixes = [tuple(map(int, color)) for color in palette]
                for index in palette_walk(mixes, GROUND_COLUMNS_PER_BLOCK, key=value):
                    self.mark(*grid[index], 16, source, gray, True, mix=mixes[index])
                self.fill_ground_gaps(left, top, source, gray)
                touches=opening_repairs.get((left,top),())
                self.opening_repair_indices.update(range(len(self.paths),len(self.paths)+len(touches)))
                self.paths.extend(touches)
        self.ground_end = len(self.paths)
        self.layers.append(self.ground_end)
        for radius,count,spacing in [(10,1842 - (self.ground_end - opening_repair_count) - 340,23),(7,120,14),(4.5,100,9)]:
            self.layer(radius,count,spacing)
        self.layer(3.3,75,5,(64,105,287,260))
        self.layer(2.7,45,4,(62,285,266,487))
        # Work back into the largest bare pockets, then develop the cabinet and inset.
        self.layer(4.2,170,8)
        self.layer(2.7,100,4,(64,105,287,260))
        self.layer(2.4,170,4,(62,276,266,512))
        self.paint_lamplight()
        self.finish_room()
        self.touchup_start = len(self.paths)
        self.touch_up_exposed_linen()
        self.add_accents(coverage_strokes('absinthe-keeper'))
        self.foreground_start = len(self.paths)
        self.photo = portrait
        for radius,count,spacing in [(10,203,17),(6.8,227,12),(4.5,205,8),(2.8,243,5)]:
            self.layer(radius,count,spacing,foreground=True)
        for region,count in [((349,223,436,331),276),((384,463,471,550),72),
                             ((39,429,121,662),89),((133,509,263,666),111)]:
            self.layer(2.05,count,3,region,foreground=True)
        self.layer(3.45,57,5,(304,344,456,592),foreground=True)
        self.layer(2.5,36,4,(38,478,246,656),foreground=True)
        # Resolve neighboring planes with small strokes before the sharpest glints.
        self.layer(2.1,100,3,(350,235,430,333),foreground=True)
        self.layer(3.2,210,5,(302,344,480,606),foreground=True)
        self.layer(3.8,140,7,(295,608,465,834),foreground=True)
        self.layer(2.3,150,4,(130,514,257,645),foreground=True)
        self.layer(2.2,60,4,(43,475,115,635),foreground=True)
        self.establish_lower_figure()
        self.finish_fabrics()
        self.finish_subject()
        for region,count in [((365,254,420,318),113),((397,480,448,527),75),
                             ((48,486,112,632),76),((138,518,256,645),87)]:
            self.layer(1.85,count,2,region,foreground=True)
        self.recover_turning_planes()
        self.finish_focal_planes()
        assert len(self.paths)==PORTRAIT_STROKES


def render(study, destination):
    root=node('svg',width='100%',height='100%',viewBox='0 0 540 960',
              role='img',aria_labelledby='title desc')
    title=node('title',id='title'); title.text='The Absinthe Keeper'
    desc=node('desc',id='desc')
    desc.text='A painted portrait of the absinthe keeper beside a lamplit cabinet, glass fountain, and bottles.'
    style=node('style')
    style.text=('.mark {fill:none;stroke-linecap:round;stroke-linejoin:round}'
                '.playing :is([data-start], [data-load]):not([data-drawn]) {visibility:hidden}')
    defs=node('defs')
    clip=node('clipPath',id='portrait-edge')
    clip.append(node('rect',width=WIDTH,height=HEIGHT))
    defs.append(clip)
    pattern=node('pattern',id='portrait-linen',width=5,height=5,patternUnits='userSpaceOnUse')
    pattern.append(node('path',d='M1 0V5M0 1H5',stroke='#cbbb87',stroke_width=1,opacity='.05'))
    pattern.append(node('path',d='M3 0V5M0 3H5',stroke='#20182d',stroke_width=1,opacity='.10'))
    defs.append(pattern)
    root.extend([title,desc,style,defs])
    painting=node('g',clip_path='url(#portrait-edge)')
    painting.append(node('rect',width=WIDTH,height=HEIGHT,fill='#c4ad83',data_canvas_ground=''))
    elapsed=0
    original_elapsed=0
    original_index=0
    layers=study.layers
    stage=0
    backdrop=node('g',aria_label='Background')
    foreground=node('g',aria_label='Foreground overpainting')
    for index,(d,pigment,width,opacity) in enumerate(study.paths):
        if index==layers[stage]:
            stage+=1
        repair=index in study.opening_repair_indices
        duration=224 if repair else 360 if index<study.ground_end else 362+(original_index*137)%108
        color='#'+''.join(f'{value:02x}' for value in pigment)
        path=node('path',d=d,stroke=color,stroke_width=f'{width:.2f}',opacity=f'{opacity:.2f}',
                  pathLength=1,data_start=elapsed,data_duration=duration,data_paint_stage=stage,**{'class':'mark'})
        if not repair:
            path.set('data-brush-seed',str(original_elapsed))
            original_elapsed+=duration
            original_index+=1
        if index<study.ground_end:
            path.set('data-paint-order','fixed')
        if study.touchup_start <= index < study.foreground_start:
            path.set('data-paint-film','solid')
        (backdrop if index<study.foreground_start else foreground).append(path)
        elapsed+=duration
    painting.extend([backdrop,foreground])
    painting.append(node('rect',width=WIDTH,height=HEIGHT,fill='url(#portrait-linen)',opacity='.56',pointer_events='none'))
    root.append(painting)
    root.append(node('script',href='paint.js?v=20'))
    ET.indent(root)
    destination.write_text(ET.tostring(root,encoding='unicode')+'\n')


if __name__ == '__main__':
    parser=ArgumentParser(description=__doc__)
    parser.add_argument('photo',type=Path)
    parser.add_argument('--output',type=Path,default=Path(__file__).with_name('absinthe-keeper.svg'))
    args=parser.parse_args()
    study=BrushStudy(reference(args.photo))
    study.paint()
    render(study,args.output)
