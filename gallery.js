// Gallery pages: click a photo to see it enlarged over a darkened page, with its title below.
// The arrows (or ← → keys) step through the gallery; Esc, the X, or a click to the left or
// right of the photo closes it. Titles come from each <img>'s data-title (none if it's empty).
(() => {
    const imgs = [...document.querySelectorAll(".photo-collection img")];
    if (!imgs.length) return;
    const single = imgs.length < 2;
    let box, big, title, i = 0;

    function build() {         // made on first use, so the page has no empty <img> until then
        box = document.createElement("dialog");
        box.className = "lightbox";
        box.setAttribute("aria-label", "Enlarged photo");
        box.innerHTML = `
            <button class="lightbox-close" type="button" aria-label="Close">×</button>
            <button class="lightbox-prev" type="button" aria-label="Previous photo"${single ? " hidden" : ""}>‹</button>
            <figure class="lightbox-figure">
                <img class="lightbox-img" alt="">
                <figcaption class="lightbox-title"></figcaption>
            </figure>
            <button class="lightbox-next" type="button" aria-label="Next photo"${single ? " hidden" : ""}>›</button>`;
        document.body.append(box);
        big = box.querySelector(".lightbox-img");
        title = box.querySelector(".lightbox-title");

        box.querySelector(".lightbox-prev").addEventListener("click", () => show(i - 1));
        box.querySelector(".lightbox-next").addEventListener("click", () => show(i + 1));
        box.querySelector(".lightbox-close").addEventListener("click", () => box.close());
        // A click to the left or right of the photo closes it; above or below it doesn't.
        // (The arrows don't close it, and Esc is handled by <dialog> itself.)
        box.addEventListener("click", e => {
            if (e.target.closest("button")) return;
            const r = big.getBoundingClientRect();
            if (e.clientX < r.left || e.clientX > r.right) box.close();
        });
        box.addEventListener("keydown", e => {
            if (single) return;
            if (e.key === "ArrowLeft") show(i - 1);
            else if (e.key === "ArrowRight") show(i + 1);
        });
        box.addEventListener("close", () => imgs[i].focus({ preventScroll: true }));
    }

    function show(n) {
        i = (n + imgs.length) % imgs.length;
        const img = imgs[i];
        big.src = img.currentSrc || img.src;
        big.alt = img.alt;
        title.textContent = img.dataset.title || "";
    }

    function open(n) {
        if (!box) build();
        show(n);
        box.showModal();
    }

    imgs.forEach((img, n) => {
        img.tabIndex = 0;
        img.setAttribute("role", "button");
        img.addEventListener("click", () => open(n));
        img.addEventListener("keydown", e => {
            if (e.key === "Enter" || e.key === " ") { e.preventDefault(); open(n); }
        });
    });
})();
