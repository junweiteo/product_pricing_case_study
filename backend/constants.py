import os

try:
	from dotenv import load_dotenv
	load_dotenv()
except Exception:
	pass

PGHOST=os.getenv("PGHOST")
PGPORT=os.getenv("PGPORT")
PGUSER=os.getenv("PGUSER")
PGDATABASE=os.getenv("PGDATABASE")

PRODUCT_REF_PATH = os.getenv("PRODUCT_REF_PATH")
COLOR_ABBREVIATIONS = {
    "spblk":"space black",
    "sp blk":"space black",
    "space black":"space black",
    "black":"black",
    "sblk":"space black",
    "blk":"black",
    "cloud white":"cloud white",
    "cldwht":"cloud white",
    "wht":"white",
    "white":"white",
    "ylw":"yellow",
    "yellow":"yellow",
    "green":"green",
    "dblue":"deep blue",
    "deep blue":"deep blue",
    "skyblu":"sky blue",
    "mistblu":"mist blue",
    "blu":"blue",
    "pur":"purple",
    "purple":"purple",
    "pnk":"pink",
    "pink":"pink",
    "lav":"lavender",
    "gld":"gold",
    "lgold":"light gold",
    "light gold":"light gold",
    "desert":"desert",
    "desert titanium":"desert",
    "nat":"natural",
    "natural":"natural",
    "natural titanium":"natural",
    "umr":"ultramarine",
    "ultramarine":"ultramarine",
    "stl": "starlight",
    "strlt": "starlight",
    "starlight":"starlight",
    "tl":"teal",
    "teal":"teal",
    "sage": "sage",
    "slv": "silver",
    "silver":"silver",
    "spg":"space gray",
    "space gray":"space gray",
    "space grey":"space gray",
    "midnight":"midnight",
    "corg":"cosmic orange",
    "corange":"cosmic orange",
    "orange": "orange"
}

STORAGE_ABBREVIATIONS = {
    "128gb": "128GB",
    "256gb": "256GB",
    "512gb": "512GB",
    "128":"128GB",
    "256": "256GB",
    "512": "512GB",
    "1tb": "1TB",
    "2tb": "2TB",
    "1t": "1TB",
    "2t": "2TB",
}
