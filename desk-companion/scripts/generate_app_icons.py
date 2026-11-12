"""Draw Shiro's geometric cat icon at the app's three sizes."""
from pathlib import Path
from PIL import Image, ImageDraw

DESTINATION = Path(__file__).resolve().parents[1] / 'web' / 'app'


def draw_icon(size):
    scale = 4
    image = Image.new('RGB', (512*scale, 512*scale), '#101b1a')
    draw = ImageDraw.Draw(image)
    def polygon(points, color):
        draw.polygon([(x*scale,y*scale) for x,y in points], fill=color)
    def ellipse(box, color):
        draw.ellipse(tuple(value*scale for value in box), fill=color)
    def line(points, color, width):
        draw.line([(x*scale,y*scale) for x,y in points], fill=color, width=width*scale)
    polygon([(100,230),(105,66),(240,170)], '#e6dfd2')
    polygon([(272,170),(407,66),(412,230)], '#e6dfd2')
    polygon([(124,190),(127,101),(208,168)], '#dda2aa')
    polygon([(304,168),(385,101),(388,190)], '#dda2aa')
    ellipse((75,139,437,440), '#f3eee4')
    ellipse((150,238,203,302), '#607b6a')
    ellipse((309,238,362,302), '#607b6a')
    ellipse((171,242,185,300), '#24352d')
    ellipse((327,242,341,300), '#24352d')
    ellipse((158,245,170,257), '#ffffff')
    ellipse((317,245,329,257), '#ffffff')
    polygon([(237,321),(275,321),(256,340)], '#d28a98')
    line([(256,338),(256,355)], '#8b6f70', 4)
    for box in [(222,338,256,372),(256,338,290,372)]:
        draw.arc(tuple(value*scale for value in box),0,180,fill='#8b6f70',width=4*scale)
    for y in (325,347,369):
        line([(82,y-9),(177,y)], '#9daba0', 4)
        line([(335,y),(430,y-9)], '#9daba0', 4)
    return image.resize((size,size), Image.Resampling.LANCZOS)


if __name__ == '__main__':
    for size in (180,192,512):
        draw_icon(size).save(DESTINATION / f'icon-{size}.png')
    print('Generated Shiro cat icons.')
