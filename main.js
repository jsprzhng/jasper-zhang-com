document.getElementById("year").textContent = new Date().getFullYear();

// Footer "email" button: copies the address and briefly reads "copied".
document.querySelectorAll(".footer-email").forEach((btn) => {
    const label = btn.querySelector(".footer-email-label");
    let timer;
    btn.addEventListener("click", async () => {
        const email = btn.dataset.email;
        try {
            await navigator.clipboard.writeText(email);
        } catch {
            const ta = Object.assign(document.createElement("textarea"), { value: email });
            document.body.append(ta);
            ta.select();
            document.execCommand("copy");
            ta.remove();
        }
        label.textContent = "copied";
        btn.classList.add("is-copied");
        clearTimeout(timer);
        timer = setTimeout(() => {
            label.textContent = "email";
            btn.classList.remove("is-copied");
        }, 1500);
    });
});
