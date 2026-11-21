document.documentElement.classList.add("js");

document.getElementById("year").textContent = new Date().getFullYear();

const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

// Splash: as you scroll through its extra height, set --p from 0 to 1 so the
// name and description fade and drift away before the content arrives.
(function () {
    const splash = document.querySelector(".splash");
    if (!splash || reduceMotion) return;

    let ticking = false;
    function update() {
        ticking = false;
        const range = splash.offsetHeight - window.innerHeight;
        const p = range > 0 ? Math.min(1, Math.max(0, window.scrollY / range)) : 0;
        splash.style.setProperty("--p", p.toFixed(4));
    }
    function request() {
        if (!ticking) { ticking = true; requestAnimationFrame(update); }
    }

    window.addEventListener("scroll", request, { passive: true });
    window.addEventListener("resize", request);
    update();
})();

// Fade and lift the nav and each section into view as they scroll in.
(function () {
    const targets = document.querySelectorAll("header.nav, main > section");
    if (reduceMotion || !("IntersectionObserver" in window)) return;

    const observer = new IntersectionObserver(function (entries) {
        entries.forEach(function (entry) {
            if (entry.isIntersecting) {
                entry.target.classList.add("is-visible");
                observer.unobserve(entry.target);
            }
        });
    }, { rootMargin: "0px 0px -10% 0px", threshold: 0.1 });

    targets.forEach(function (el) {
        el.classList.add("reveal");
        observer.observe(el);
    });
})();

// Project strip: edge fades that only show when there's more to scroll,
// and arrow buttons that glide one card at a time.
(function () {
    const strip = document.getElementById("project-strip");
    const controls = document.querySelector(".scroll-controls");
    const buttons = document.querySelectorAll(".scroll-btn");
    if (!strip) return;

    function update() {
        const max = strip.scrollWidth - strip.clientWidth;
        const atStart = strip.scrollLeft <= 1;
        const atEnd = strip.scrollLeft >= max - 1;
        strip.classList.toggle("fade-l", !atStart);
        strip.classList.toggle("fade-r", !atEnd);
        buttons.forEach(function (b) {
            b.disabled = b.dataset.dir === "-1" ? atStart : atEnd;
        });
        if (controls) controls.hidden = max <= 1;
    }

    buttons.forEach(function (b) {
        b.addEventListener("click", function () {
            const card = strip.querySelector(".project");
            const step = card ? card.offsetWidth + 16 : strip.clientWidth * 0.8;
            strip.scrollBy({ left: step * Number(b.dataset.dir) });
        });
    });

    strip.addEventListener("scroll", update, { passive: true });
    window.addEventListener("resize", update);
    update();
})();
