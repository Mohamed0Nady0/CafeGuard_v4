# CafeGuard

أداة إدارة GameLoop و PUBG Mobile للسايبر (Windows 10/11).

## أول مرة
1. `pip install -r requirements.txt`
2. `python tools/make_keys.py` ثم ضع المفتاح الخاص في GitHub: Settings > Secrets and variables > Actions باسم `SIGNING_KEY` واحتفظ بنسخة منه في مكان آمن.
3. ارفع الكود:

```
git init
git add .
git commit -m "v7.0.0"
git branch -M main
git remote add origin https://github.com/Mohamed0Nady0/CafeGuard_v4.git
git push -u origin main
git tag v7.0.0
git push origin v7.0.0
```

4. وزّع `CafeGuard.exe` من صفحة Releases.

## إصدار تحديث
عدّل `version.py` (مثلاً 7.0.1) ثم:

```
git commit -am "v7.0.1"
git push
git tag v7.0.1
git push origin v7.0.1
```
