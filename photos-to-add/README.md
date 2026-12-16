# Photos to add

Drop photos into the folder named after their gallery (for example `crown-mountain/`), then run
this from the repo root:

```
.venv/Scripts/python.exe -m tools.gallery
```

For each photo it:

1. makes a web-sized copy (1600 px on the long side, WebP) with all metadata removed,
   including GPS location, in `images/galleries/<gallery>/`
2. adds it as the last photo on `gallery-<gallery>.html`, with an empty title
   (`data-title`) and a generic description (`alt`: "A photo from <gallery name>") to fill in
3. moves the original to `added/<gallery>/`, so it isn't added twice

There's one folder per gallery page; running the command creates any that are missing.
Supported types: JPEG, PNG, WebP and TIFF (export HEIC photos as JPEG first).
Nothing in this folder except this README is committed.
