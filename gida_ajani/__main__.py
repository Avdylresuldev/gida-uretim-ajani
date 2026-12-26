"""python -m gida_ajani          kendi verinle kur ve çalıştır
python -m gida_ajani --demo   girişsiz, örnek veriyle dene
"""

from gida_ajani.calistir import baslat
from gida_ajani.web import uygulama

if __name__ == "__main__":
    baslat("Üretim Asistanı", 5005, uygulama)
