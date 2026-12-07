"""Pastel fills and darker contours for the stable, post-fit cluster identifiers."""
import colorsys

BASE = ['B4CDEF','CFBCEE','F2BCB2','A5CDE2','EDC79D','BBBEED','E5B7D3','C8C9AA',
        'B2BDE2','F1C1CF','C8B4DC','E7CC95','B6CEE0','D9BCCA','C2BFCF','E2C3A8',
        'AFC3DC','D4B4C5','F0BD99','CBC5E9']
STATS = [('#8FD4AD','#247348'),('#65C59D','#18684C')]
def colors(index, stat_index=None):
    if stat_index is not None:return STATS[stat_index % len(STATS)]
    hx=BASE[index % len(BASE)]
    rgb=tuple(int(hx[i:i+2],16)/255 for i in (0,2,4))
    h,l,s=colorsys.rgb_to_hls(*rgb)
    level=index//len(BASE)
    h=(h+.013*level)%1
    def hexcolor(values):return '#'+''.join(f'{round(v*255):02X}' for v in values)
    return (hexcolor(colorsys.hls_to_rgb(h,min(.87,l+.012*level),s)),
            hexcolor(colorsys.hls_to_rgb(h,.42,min(.55,s))))
