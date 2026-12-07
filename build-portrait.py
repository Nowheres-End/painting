"""Build the animated opening portrait from a local reference photograph."""
from argparse import ArgumentParser
from math import atan2, cos, exp, hypot, pi, sin
from pathlib import Path
from random import Random
from xml.etree import ElementTree as ET

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageOps

from palette_order import palette_walk, value

WIDTH, HEIGHT = 540, 960
GROUND_COLUMNS, GROUND_ROWS = 16, 80
GROUND_ROWS_PER_BLOCK = 8
GROUND_COLUMNS_PER_BLOCK = 4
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
    grade += np.clip((value-100)/126,0,1) * np.array([18,9,-4])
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
        mask.polygon([(333,239),(348,211),(391,203),(420,217),(429,253),(424,278),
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
        elif edge > 7:
            direction = atan2(gy,gx)+pi/2+r.uniform(-.22,.22)
        else:
            direction = self.material_direction(x,y)
        ux,uy=cos(direction),sin(direction)
        length=min(41.4, radius*r.uniform(2.4,3.65))
        if coarse:
            length=r.uniform(38,41.4) if radius == 16 else r.uniform(18,29)
        x0,y0=x-ux*length*.52,y-uy*length*.52
        x1,y1=x+ux*length*.48,y+uy*length*.48
        bend=r.uniform(-.07,.07)*length if coarse else r.uniform(-.29,.29)*length
        xq,yq=x-uy*bend,y+ux*bend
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
        painted=f'M{x0:.2f} {y0:.2f}Q{xq:.2f} {yq:.2f} {x1:.2f} {y1:.2f}'
        self.paths.append((painted,color,width,opacity))

        points=[((1-t)**2*x0+2*(1-t)*t*xq+t*t*x1,
                 (1-t)**2*y0+2*(1-t)*t*yq+t*t*y1)
                for t in (i/6 for i in range(7))]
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
        for _ in range(6):
            patch = np.asarray(self.surface.crop((x0, y0, x1, y1)))
            bare = np.uint8(np.all(patch == LINEN, axis=2)) * 255
            if not bare.any():
                break
            nearby = np.asarray(Image.fromarray(bare).filter(ImageFilter.BoxBlur(5)))
            y, x = np.unravel_index(np.argmax(nearby.astype(int) + bare.astype(int)), bare.shape)
            self.mark(x0 + x, y0 + y, 7, field, gray, coarse=True)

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
        ]
        for path,pigment,width in accents:
            color=tuple(int(pigment[i:i+2],16) for i in (1,3,5))
            self.paths.append((path,color,width,.87))
        self.layers.append(len(self.paths))

    def paint(self):
        portrait = self.photo
        self.photo = self.backdrop()
        source=np.asarray(self.photo.filter(ImageFilter.GaussianBlur(14)),dtype=np.int16)
        gray=source[:,:,0]*.22+source[:,:,1]*.66+source[:,:,2]*.12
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
        self.ground_end = len(self.paths)
        self.layers.append(self.ground_end)
        for radius,count,spacing in [(12,1842 - self.ground_end - 220,23),(8,120,14),(5,100,9)]:
            self.layer(radius,count,spacing)
        self.foreground_start = len(self.paths)
        self.photo = portrait
        for radius,count,spacing in [(11,265,18),(7,255,12),(4.5,260,8),(2.8,286,5)]:
            self.layer(radius,count,spacing,foreground=True)
        for region,count in [((349,223,436,331),276),((384,463,471,550),72),
                             ((39,429,121,662),89),((133,509,263,666),111)]:
            self.layer(2.05,count,3,region,foreground=True)
        self.finish_subject()
        assert len(self.paths)==3500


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
    painting.append(node('rect',width=WIDTH,height=HEIGHT,fill='#c4ad83'))
    elapsed=0
    layers=study.layers
    stage=0
    backdrop=node('g',aria_label='Background')
    foreground=node('g',aria_label='Foreground overpainting')
    for index,(d,pigment,width,opacity) in enumerate(study.paths):
        if index==layers[stage]:
            stage+=1
        duration=360 if index<study.ground_end else 362+(index*137)%108
        color='#'+''.join(f'{value:02x}' for value in pigment)
        path=node('path',d=d,stroke=color,stroke_width=f'{width:.2f}',opacity=f'{opacity:.2f}',
                  pathLength=1,data_start=elapsed,data_duration=duration,data_paint_stage=stage,**{'class':'mark'})
        if index<study.ground_end:
            path.set('data-paint-order','fixed')
        (backdrop if index<study.foreground_start else foreground).append(path)
        elapsed+=duration
    painting.extend([backdrop,foreground])
    painting.append(node('rect',width=WIDTH,height=HEIGHT,fill='url(#portrait-linen)',pointer_events='none'))
    root.append(painting)
    root.append(node('script',href='paint.js?v=17'))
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
