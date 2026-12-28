if (window.top === window && sessionStorage.getItem("careToken")) {
  window.location.replace("/dashboard");
}

const navToggle = document.querySelector("#navToggle");
const navLinks = document.querySelector("#navLinks");

function closeNavigation() {
  navLinks.classList.remove("is-open");
  navToggle.setAttribute("aria-expanded", "false");
  navToggle.setAttribute("aria-label", "Open navigation");
}

navToggle.addEventListener("click", () => {
  const isOpen = navToggle.getAttribute("aria-expanded") === "true";
  navLinks.classList.toggle("is-open", !isOpen);
  navToggle.setAttribute("aria-expanded", String(!isOpen));
  navToggle.setAttribute("aria-label", isOpen ? "Open navigation" : "Close navigation");
});

navLinks.addEventListener("click", event => {
  if (event.target.closest("a")) closeNavigation();
});

document.addEventListener("click", event => {
  if (!event.target.closest(".site-nav")) closeNavigation();
});

document.addEventListener("keydown", event => {
  if (event.key === "Escape") closeNavigation();
});

document.querySelector("#currentYear").textContent = String(new Date().getFullYear());

const contactForm = document.querySelector("#contactForm");
contactForm.addEventListener("submit", event => {
  event.preventDefault();
  document.querySelector("#formNote").textContent =
    "This demo form is not connected to a mail service; your message was not sent.";
  contactForm.reset();
});

const revealItems = document.querySelectorAll(".reveal");
if ("IntersectionObserver" in window) {
  document.documentElement.classList.add("js-ready");
  const revealObserver = new IntersectionObserver(entries => {
    entries.forEach(entry => {
      if (entry.isIntersecting) {
        entry.target.classList.add("is-visible");
        revealObserver.unobserve(entry.target);
      }
    });
  }, { threshold: 0.12 });
  revealItems.forEach(item => revealObserver.observe(item));
} else {
  revealItems.forEach(item => item.classList.add("is-visible"));
}

const sectionObserver = new IntersectionObserver(entries => {
  entries.forEach(entry => {
    if (!entry.isIntersecting) return;
    document.querySelectorAll(".nav-link").forEach(link => {
      link.classList.toggle("active", link.hash === `#${entry.target.id}`);
    });
  });
}, { rootMargin: "-30% 0px -60% 0px", threshold: 0 });

document.querySelectorAll("main section[id]").forEach(section => {
  sectionObserver.observe(section);
});
