// Project sliders: adds arrows to each .slider, a strip of photos/videos side by side.
// Each press scrolls the strip along by one; swiping and the ← → keys work too. The strip is
// plain HTML, so without this script it can still be scrolled sideways. A video plays only
// while it's on screen, and gets a pause button that shows on hover (or once it's paused).
document.querySelectorAll(".slider").forEach((slider) => {
    const track = slider.querySelector(".slider-track");
    const slides = [...track.children];
    const still = matchMedia("(prefers-reduced-motion: reduce)");
    let target = 0, settle;          // where the strip is, or is scrolling to

    const button = (cls, label, text = "") => {
        const b = document.createElement("button");
        b.type = "button";
        b.className = cls;
        b.setAttribute("aria-label", label);
        b.textContent = text;
        return b;
    };

    const prev = button("slider-arrow slider-prev", "Previous", "‹");
    const next = button("slider-arrow slider-next", "Next", "›");
    slider.append(prev, next);

    const end = () => track.scrollWidth - track.clientWidth;
    function mark(x) {
        target = x;
        // aria-disabled, not disabled: the arrow keeps keyboard focus at either end
        prev.setAttribute("aria-disabled", x <= 2);
        next.setAttribute("aria-disabled", x >= end() - 2);
    }
    function step(dir) {
        // Scroll positions that centre each slide, none past either end
        const stops = slides.map((s) =>
            Math.max(0, Math.min(end(), s.offsetLeft + (s.offsetWidth - track.clientWidth) / 2)));
        const x = dir > 0 ? stops.find((s) => s > target + 2) : stops.findLast((s) => s < target - 2);
        if (x === undefined) return;
        mark(x);
        track.scrollTo({ left: x, behavior: still.matches ? "instant" : "smooth" });
    }

    prev.addEventListener("click", () => step(-1));
    next.addEventListener("click", () => step(1));
    slider.addEventListener("keydown", (e) => {
        if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
        e.preventDefault();
        step(e.key === "ArrowRight" ? 1 : -1);
    });
    // After a swipe or a resize, catch up with where the strip ended up.
    const sync = () => {
        clearTimeout(settle);
        settle = setTimeout(() => mark(track.scrollLeft), 120);
    };
    track.addEventListener("scroll", sync);
    addEventListener("resize", sync);
    mark(track.scrollLeft);

    slider.querySelectorAll("video").forEach((video) => {
        let paused = still.matches;      // the visitor's choice; no autoplay with reduced motion
        const toggle = button("slider-play", "");
        const label = () => {
            toggle.setAttribute("aria-label", video.paused ? "Play video" : "Pause video");
            toggle.classList.toggle("is-paused", video.paused);
            toggle.classList.toggle("is-shown", paused);
        };
        const play = () => video.play().catch((e) => {
            if (e.name === "NotAllowedError") { paused = true; label(); }   // autoplay blocked: offer the button
        });
        const flip = () => {
            paused = !video.paused;
            if (paused) video.pause(); else play();
        };
        toggle.addEventListener("click", flip);
        video.addEventListener("click", flip);
        video.addEventListener("play", label);
        video.addEventListener("pause", label);
        video.after(toggle);
        label();
        new IntersectionObserver(([entry]) => {
            if (!entry.isIntersecting) video.pause();
            else if (!paused) play();
        }, { threshold: 0.4 }).observe(video);
    });
});
