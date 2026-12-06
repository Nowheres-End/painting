"""Compose the harbor, garden, and desert editions from the painted bottle and glass."""
from copy import deepcopy
from math import cos, pi, sin
from pathlib import Path
from random import Random
from xml.etree import ElementTree as ET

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


def harbor(b):
    b.bands(24,-10,970,['#202e56','#233b66','#263962','#2f4d75'],55,23,(-80,620))
    b.bands(36,17,606,['#3d608c','#5376a0','#647fa8','#405a85','#2f517e'],3.5,28,(-28,567))
    for radius in range(48,90,4):
        b.ring(142,191,radius,radius*.90,'#788db2',2.2,.2,5.9)
    for i in range(14):
        y=159+i*4.7
        x=142-(max(0,38**2-(y-191)**2))**.5
        b.line(f'M{x:.1f} {y:.1f}q15 -5 32 -5',['#f1d89a','#e5c080','#eecb8b'][i%3],6)
    b.bands(22,464,680,['#385f85','#466f97','#375b88','#587e9b'],16,6,(-45,585))
    for i in range(10):
        x=20+i*47
        y=481+13*sin(i*.92)
        b.line(f'M{x-17} {y+8:.1f}q14 8 34 -2','#243451',6.4)
        b.line(f'M{x} {y+7:.1f}v{-17-i%4*4}', '#d3bb89', 1.7)
    b.flecks(36,(8,493,501,650),['#7ca0bb','#a1adb7','#cbb88c','#5d83a9'],(1.3,4.5),(10,34))
    b.bands(12,659,972,['#38546a','#3d5e75','#405c70','#456075'],37,4,(-60,610))
    b.bands(22,666,951,['#6c8792','#526f85','#58728c','#314c69'],3.7,7,(-29,580))


def garden(b):
    b.bands(25,-12,970,['#30263d','#3d293e','#492c43','#533243'],57,22,(-80,620))
    b.bands(35,12,639,['#694458','#74464f','#643b50','#8a4f57','#51334d'],4.8,26,(-40,595))
    for i in range(19):
        x=17+i*28
        y=190+112*sin(i*.38+1.3)
        b.line(f'M{x-37} 708Q{x+57} {y+193:.1f} {x} {y:.1f}', ['#61755b','#52664f','#748269'][i%3], 3.6)
        b.line(f'M{x+15} {y+113:.1f}q-21 -38 -60 -53', '#768468', 4.5)
    b.flowers([(43,170),(77,297),(113,205),(174,120),(391,176),(430,269),(480,159),(518,325)],
              ['#8d414f','#ad4857','#c95661','#a23a50','#d66b6e'],7,22)
    b.bands(13,645,972,['#6e404d','#754653','#784b54','#684251'],34,6,(-55,600))
    b.bands(21,651,960,['#8c5760','#9d6769','#7e505b','#a66d6b'],3.8,12,(-34,581))


def desert(b):
    b.bands(24,-20,974,['#53374e','#75435a','#a05c62','#bc7068','#cf886c','#e0a574',
                           '#e5ac75','#d48a66','#b97058','#955a53','#80514e'],60,13,(-70,610))
    for i in range(17):
        y=161+i*5.3
        w=max(5,(max(0,49**2-(y-205)**2))**.5)
        b.line(f'M{382-w:.1f} {y:.1f}Q382 {y-3:.1f} {382+w:.1f} {y:.1f}',
               ['#f9d588','#f7df9f','#f6ce7b'][i%3],7)
    b.bands(18,33,346,['#93566a','#b47476','#d19178','#edb487'],3.1,19,(-42,580))
    for i in range(27):
        y=340+i*8.8
        b.line(f'M-30 {y+37:.1f}L86 {y-29:.1f}L188 {y-40:.1f}L244 {y+6:.1f}'
               f'L330 {y-20:.1f}L398 {y-14:.1f}L571 {y+39:.1f}',
               ['#754b59','#8a5257','#a06562','#9b5d55'][i%4],12)
    for i in range(16):
        k=i*3.2
        b.line(f'M{312+k*.22:.1f} {475+k*.22:.1f}Q{413+k*.27:.1f} 539 {326+k:.1f} '
               f'579Q{232+k:.1f} 634 {357+k*1.19:.1f} 690',
               ['#b68764','#d0a373','#c19169','#ddae79'][i%4],5)
    b.bands(13,662,972,['#9b6845','#a36e43','#b07648','#aa7347'],35,2,(-55,600))
    b.bands(23,677,968,['#c28d59','#d0a069','#835c49','#af7b56'],3.6,8,(-38,585))


def contact_shadows(b, centers, color):
    for x, y, radius in centers:
        for i in range(6):
            reach = radius * (1 - abs(i - 2) * .09)
            b.line(f'M{x-reach:.1f} {y+i*2:.1f}Q{x} {y+13+i*2:.1f} {x+reach:.1f} {y+i*2-2:.1f}',
                   color, 4.5, .42)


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
        for bristle in range(7):
            dy = (bristle - 3) * stride
            lag = .004 + abs(bristle - 3) * .003 + (bristle * 7 % 11) * .0018
            bundle.append(element('path', d=line.get('d'), stroke_width=f'{stride*1.2:.2f}',
                                  pathLength=1, transform=f'translate(0 {dy:.2f})',
                                  style=f'--lag:{lag:.4f}', **{'class': 'bristle'}))
        mask.append(bundle)
        defs.append(mask)
        line.set('mask', f'url(#{id})')


def foreground(b, kind, count):
    if kind == 'boheme-bleue':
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
        for x,y in [(104,866),(174,921),(254,864),(327,907)]:
            for i in range(8):
                a=i*pi/4
                b.line(f'M{x} {y}l{18*cos(a):.1f} {13*sin(a):.1f}', ['#5b3b36','#794738','#906049'][i%3],4.7)
        b.flecks(count-len(b.paths),(72,832,390,946),['#91604c','#ca935c','#e2ab70'],(1.1,2.5),(6,19))


EDITIONS = {
    'boheme-bleue': ('The Blue Harbor', 'Bohème Bleue', harbor, 24, 'translate(254 -13) scale(.88 .97)',
                    'translate(-248 89) scale(.98 .89)', '#52738e', '#556f85',
                    'a moonlit harbor, a bottle on the right, and a glass beside lemon peel'),
    'crimson': ('The Crimson Garden', 'Crimson', garden, 51, 'translate(-65 11) scale(1.18 1.02)',
                'translate(98 177) scale(.84 .79)', '#7a4b58', '#956079',
                'red flowers at dusk, a tall bottle, and a low glass on a plum table'),
    'detour': ('The Long Road', 'Detour', desert, 87, 'translate(-50 142) scale(.98 .86)',
               'translate(-32 199) scale(1.03 .76)', '#996043', '#b1845c',
               'a winding road through warm mesas, an amber-toned bottle, and star anise'),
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


def scene(source, slug, config):
    title,label,background,seed,bottle_transform,glass_transform,bottle_color,glass_color,description=config
    root=deepcopy(source)
    art=named(root,'still')
    children=list(art)
    bottle_start=next(i for i,e in enumerate(children) if e.get('mask')=='url(#detail-paint-1)')
    glass_start=next(i for i,e in enumerate(children) if e.get('mask')=='url(#detail-paint-5)')
    herbs_start=next(i for i,e in enumerate(children) if e.get('d','').startswith('M73 896q'))
    first_detail=int(named(root,'detail-paint-1')[0].get('data-start'))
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
        'boheme-bleue': ([(336,708,75),(115,779,70)], '#273a53', ['#648498','#81929a']),
        'crimson': ([(166,766,102),(412,795,61)], '#493040', ['#a06c71','#876372']),
        'detour': ([(135,778,90),(358,790,66)], '#715044', ['#be926d','#c69d73']),
    }
    centers, shadow, highlights = floor_finishes[slug]
    durations = [d for t,d in schedule if t<first_detail]
    brush.flecks(len(durations)-len(brush.paths)-12,(0,693,498,956),highlights,(1,3),(6,23))
    contact_shadows(brush,centers,shadow)
    paths = fit_marks(brush,durations,0,first_detail,(0,0,0,0),highlights)
    bristle_masks(defs,paths)
    backdrop.extend(paths)
    bottle=element('g',transform=bottle_transform,aria_label=f'{label} bottle')
    bottle.extend(children[bottle_start:glass_start])
    tint(bottle,bottle_color,.40)
    glass=element('g',transform=glass_transform,aria_label='Absinthe glass and spoon')
    glass.extend(children[glass_start:herbs_start])
    tint(glass,glass_color,.38)
    garnish=element('g',aria_label='Foreground garnish')
    garnish_brush=Brush(seed+103)
    last_durations=[d for t,d in schedule if t>=first_herb]
    foreground(garnish_brush,slug,len(last_durations))
    garnish.extend(fit_marks(garnish_brush,last_durations,first_herb,end,(0,0,0,0),['#ffffff']))

    art[:]=[children[0],backdrop,bottle,glass,garnish,children[-1]]
    named(root,'title').text=title
    named(root,'desc').text=f'A Van Gogh–inspired painting for Nowhere’s End {label}, with {description}.'
    image=named(root,'bottle-label')
    image.set('href',f'labels/{slug}.webp')
    image.set('aria-label',f'{label} bottle label')
    assert len([e for e in root.iter() if e.get('data-start') is not None])==3500
    result=ET.tostring(root,encoding='unicode').replace(' />','/>')
    (HERE/f'{slug}.svg').write_text(result+'\n')


if __name__=='__main__':
    source=ET.parse(HERE/'the-green-hour.svg').getroot()
    for slug,config in EDITIONS.items():
        scene(source,slug,config)
