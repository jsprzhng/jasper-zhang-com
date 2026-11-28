// Hero contour background: picks a random hike from topo/manifest.json, inlines its SVG
// behind the hero text, and draws it in. Any failure leaves the hero as plain text.
(function () {
    "use strict";

    var hero = document.querySelector(".hero[data-topo-manifest]");
    if (!hero || !window.fetch || !window.DOMParser) return;

    var layer = hero.querySelector(".topo");
    var tag = hero.querySelector(".topo-tag");
    var tagText = hero.querySelector(".topo-tag-text");
    var another = hero.querySelector(".topo-another");
    var marker = hero.querySelector(".topo-marker");
    var card = hero.querySelector(".topo-card");
    var cardImg = card.querySelector("img");
    var cardCap = card.querySelector("figcaption");
    var reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)");

    var LAST_KEY = "topo:last", SESSION_KEY = "topo:drawn";
    var hikes = [], current = null, loadToken = 0, markerPoint = null;

    // ---- storage can throw (private mode, disabled cookies), so wrap every access
    function store(kind, key, value) {
        try {
            var s = window[kind];
            if (value === undefined) return s.getItem(key);
            s.setItem(key, value);
        } catch (e) { /* storage unavailable: behave as a first visit */ }
        return null;
    }

    function pick(exclude) {
        var pool = hikes.filter(function (h) { return h.slug !== exclude; });
        if (!pool.length) pool = hikes;
        return pool[Math.floor(Math.random() * pool.length)];
    }

    // ---- draw-in: delay = normalised elevation × 0.6 s, +0.25 s for minor lines
    function setDelays(svg) {
        var paths = svg.querySelectorAll("path[data-elev]");
        var lo = Infinity, hi = -Infinity;
        paths.forEach(function (p) {
            var e = +p.getAttribute("data-elev");
            if (e < lo) lo = e;
            if (e > hi) hi = e;
        });
        paths.forEach(function (p) {
            var n = hi > lo ? (p.getAttribute("data-elev") - lo) / (hi - lo) : 0;
            var d = n * 0.6 + (p.classList.contains("minor") ? 0.25 : 0);
            p.style.setProperty("--d", d.toFixed(3) + "s");
        });
    }

    function show(hike, mode) {
        var token = ++loadToken;
        return fetch(hike.svg).then(function (r) {
            if (!r.ok) throw new Error("svg " + r.status);
            return r.text();
        }).then(function (text) {
            if (token !== loadToken) return;                 // a newer request won
            var doc = new DOMParser().parseFromString(text, "image/svg+xml");
            var svg = doc.documentElement;
            if (!svg || svg.nodeName.toLowerCase() !== "svg" || doc.querySelector("parsererror")) {
                throw new Error("bad svg");
            }
            svg = document.importNode(svg, true);
            svg.setAttribute("focusable", "false");
            setDelays(svg);

            hideCard();
            layer.classList.remove("is-drawing", "is-fading");
            layer.replaceChildren(svg);
            void layer.offsetWidth;                          // restart animations on swap
            var animate = !reduceMotion.matches;
            if (animate && mode === "draw") layer.classList.add("is-drawing");
            else if (animate && mode === "fade") layer.classList.add("is-fading");

            current = hike;
            store("localStorage", LAST_KEY, hike.slug);
            tagText.textContent = hike.name + " · " + hike.coords + " · elev. " + hike.elev;
            tag.classList.toggle("is-delayed", animate && mode === "draw");
            tag.hidden = false;
            another.hidden = hikes.length < 2;
            setupMarker(svg, hike);
        });
    }

    // ---- photo marker
    function setupMarker(svg, hike) {
        var g = svg.querySelector(".photo-marker");
        markerPoint = g && hike.photo ? g : null;
        marker.hidden = !markerPoint;
        if (!markerPoint) { fitView(); return; }
        marker.setAttribute("aria-label", "Photo taken at " + hike.name);
        cardImg.alt = "Photo taken at " + hike.name;
        cardImg.removeAttribute("src");                       // load only when first opened
        cardImg.dataset.src = hike.photo;
        cardCap.textContent = hike.name;
        placeMarker();
    }

    function textRect() {
        var a = hero.querySelector("h1").getBoundingClientRect();
        var b = hero.querySelector(".hero > p").getBoundingClientRect();
        return { left: Math.min(a.left, b.left), top: Math.min(a.top, b.top),
                 right: Math.max(a.right, b.right), bottom: Math.max(a.bottom, b.bottom) };
    }

    // 'slice' crops the map to the hero's shape around its centre. When that would crop the
    // photo marker away (e.g. a tall phone screen), shift the crop just enough to keep it in view.
    // Also publishes --topo-px (SVG units per CSS pixel) so line widths stay constant on screen
    // without vector-effect: non-scaling-stroke, which breaks pathLength dashes in Chrome
    // (the draw-in stopped part-way whenever the map was drawn larger than its viewBox).
    function fitView() {
        var svg = layer.querySelector("svg");
        if (!svg) return;
        if (!svg.dataset.vb) svg.dataset.vb = svg.getAttribute("viewBox");
        var vb = svg.dataset.vb.split(/[\s,]+/).map(Number), W = vb[2], H = vb[3];
        var cw = layer.clientWidth, ch = layer.clientHeight;
        if (!cw || !ch) return;
        var s = Math.max(cw / W, ch / H), vw = cw / s, vh = ch / s;
        layer.style.setProperty("--topo-px", (1 / s).toFixed(4));
        var g = markerPoint && markerPoint.getAttribute("transform");
        var m = g && /translate\(\s*([-\d.]+)[\s,]+([-\d.]+)/.exec(g);
        if (!m) { svg.setAttribute("viewBox", svg.dataset.vb); return; }
        var x0 = (W - vw) / 2, y0 = (H - vh) / 2, mx = +m[1], my = +m[2];
        var mxm = vw * 0.12, mym = vh * 0.15;
        if (mx < x0 + mxm) x0 = mx - mxm;
        if (mx > x0 + vw - mxm) x0 = mx - vw + mxm;
        if (my < y0 + mym) y0 = my - mym;
        if (my > y0 + vh - mym) y0 = my - vh + mym;
        x0 = Math.max(0, Math.min(x0, W - vw));
        y0 = Math.max(0, Math.min(y0, H - vh));
        svg.setAttribute("viewBox", [x0, y0, vw, vh].map(function (v) { return +v.toFixed(1); }).join(" "));
    }

    function placeMarker() {
        fitView();
        if (!markerPoint) return;
        var h = hero.getBoundingClientRect();
        var m = markerPoint.getBoundingClientRect();         // the SVG circle, wherever 'slice' put it
        var x = m.left + m.width / 2, y = m.top + m.height / 2;
        var t = textRect(), pad = 20;
        var offscreen = x < h.left + 16 || x > h.right - 16 || y < h.top + 16 || y > h.bottom - 56;
        var underText = x > t.left - pad && x < t.right + pad && y > t.top - pad && y < t.bottom + pad;
        marker.hidden = offscreen || underText;
        // snap to whole device pixels so the pulse ring isn't resampled between pixels
        var dpr = window.devicePixelRatio || 1;
        var px = function (v) { return Math.round(v * dpr) / dpr; };
        marker.style.transform = "translate(" + px(x - h.left) + "px," + px(y - h.top) + "px)";
        if (!card.hidden) placeCard();
    }

    function placeCard() {
        var h = hero.getBoundingClientRect();
        var m = marker.getBoundingClientRect();
        var cw = card.offsetWidth, ch = card.offsetHeight, gap = 12, edge = 12;
        var vw = document.documentElement.clientWidth;
        // prefer right of the marker, else left; vertically centred, then clamped on screen
        var x = m.right + gap;
        if (x + cw > Math.min(vw, h.right) - edge) x = m.left - gap - cw;
        x = Math.max(h.left + edge, Math.min(x, Math.min(vw, h.right) - edge - cw));
        var y = m.top + m.height / 2 - ch / 2;
        y = Math.max(h.top + edge, Math.min(y, h.bottom - edge - ch));
        card.style.transform = "translate(" + Math.round(x - h.left) + "px," + Math.round(y - h.top) + "px)";
    }

    function showCard() {
        if (!card.hidden) return;
        if (cardImg.dataset.src && !cardImg.getAttribute("src")) cardImg.src = cardImg.dataset.src;
        card.hidden = false;
        marker.setAttribute("aria-expanded", "true");
        placeCard();
    }

    function hideCard() {
        openedByHover = false;
        if (card.hidden) return;
        card.hidden = true;
        marker.setAttribute("aria-expanded", "false");
    }

    var hoverTimer = 0, openedByHover = false;
    function isMouse(e) { return e.pointerType === "mouse"; }
    marker.addEventListener("pointerenter", function (e) {
        if (!isMouse(e)) return;
        clearTimeout(hoverTimer);
        if (card.hidden) { showCard(); openedByHover = true; }
    });
    marker.addEventListener("pointerleave", function (e) { if (isMouse(e)) hoverTimer = setTimeout(hideCard, 150); });
    card.addEventListener("pointerenter", function (e) { if (isMouse(e)) clearTimeout(hoverTimer); });
    card.addEventListener("pointerleave", function (e) { if (isMouse(e)) hoverTimer = setTimeout(hideCard, 150); });
    // Tap / click / Enter toggles; but a click on a card that hover just opened keeps it open.
    marker.addEventListener("click", function () {
        if (openedByHover) { openedByHover = false; return; }
        card.hidden ? showCard() : hideCard();
    });
    marker.addEventListener("focus", function () { if (marker.matches(":focus-visible")) showCard(); });
    marker.addEventListener("blur", function () { setTimeout(function () {
        if (!card.contains(document.activeElement) && document.activeElement !== marker) hideCard();
    }, 0); });
    document.addEventListener("keydown", function (e) {
        if (e.key === "Escape" && !card.hidden) { hideCard(); marker.focus({ preventScroll: true }); }
    });
    document.addEventListener("pointerdown", function (e) {
        if (!card.hidden && !card.contains(e.target) && !marker.contains(e.target)) hideCard();
    });

    another.addEventListener("click", function () {
        if (hikes.length < 2) return;
        show(pick(current && current.slug), "draw").catch(function () { /* keep the current map */ });
    });

    if (window.ResizeObserver) new ResizeObserver(placeMarker).observe(hero);
    else window.addEventListener("resize", placeMarker);

    // ---- start
    fetch(hero.getAttribute("data-topo-manifest")).then(function (r) {
        if (!r.ok) throw new Error("manifest " + r.status);
        return r.json();
    }).then(function (list) {
        hikes = (Array.isArray(list) ? list : []).filter(function (h) { return h && h.slug && h.svg; });
        if (!hikes.length) return;
        var firstInSession = store("sessionStorage", SESSION_KEY) !== "1";
        store("sessionStorage", SESSION_KEY, "1");
        return show(pick(store("localStorage", LAST_KEY)), firstInSession ? "draw" : "fade");
    }).catch(function () {
        layer.replaceChildren();       // fail quietly: the hero is fine without a background
        tag.hidden = true;
        marker.hidden = true;
    });
})();
