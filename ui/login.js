/* Sign-in: the server sets an HttpOnly cookie and answers with the role's home page. */
const form = document.getElementById("loginForm");
const errorBox = document.getElementById("loginError");
const button = document.getElementById("loginBtn");

form.addEventListener("submit", async event => {
  event.preventDefault();
  errorBox.classList.add("hidden");
  const username = document.getElementById("username").value.trim();
  const password = document.getElementById("password").value;
  if (!username || !password) {
    errorBox.textContent = "Nhập tên đăng nhập và mật khẩu.";
    errorBox.classList.remove("hidden");
    return;
  }
  button.disabled = true;
  button.textContent = "Đang đăng nhập...";
  try {
    const res = await fetch("/api/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username, password })
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
    window.location.href = data.home;
  } catch (err) {
    errorBox.textContent = err.message;
    errorBox.classList.remove("hidden");
    button.disabled = false;
    button.textContent = "Đăng nhập";
  }
});
