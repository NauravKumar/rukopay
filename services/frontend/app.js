const $ = id => document.getElementById(id);
const rupees = n => "₹" + Number(n).toLocaleString("en-IN");
const when = time => new Date(time).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" });
let token = sessionStorage.getItem("token");
let payments = [];
let messageTimer;

// ---------- Small helpers ----------

// Makes an element. Text is added as plain text, so it can never run as code.
function make(tag, text, className) {
  const element = document.createElement(tag);
  if (text) element.textContent = text;
  if (className) element.className = className;
  return element;
}

function say(text, isError) {
  clearTimeout(messageTimer);
  $("message").textContent = text;
  $("message").className = isError ? "error" : "";
  $("message").hidden = false;
  messageTimer = setTimeout(() => $("message").hidden = true, isError ? 10000 : 5000);
}

// Every request goes to the API gateway, with the login token attached
async function api(method, path, body) {
  let reply;
  try {
    reply = await fetch("/api" + path, {
      method,
      headers: { "Content-Type": "application/json", ...(token && { Authorization: "Bearer " + token }) },
      body: body && JSON.stringify(body),
    });
  } catch {
    throw new Error("Can't reach RukoPay. Check your connection and try again.");
  }
  const data = await reply.json().catch(() => ({}));
  if (reply.ok) return data;
  if (reply.status === 401 && token) { logout(); throw new Error("Your login ended. Log in again."); }
  if (typeof data.detail === "string") throw new Error(data.detail);
  if (reply.status === 422) throw new Error("Something you typed isn't allowed. Check each box and try again.");
  throw new Error(`RukoPay isn't responding (error ${reply.status}). Try again in a minute.`);
}

// Runs an action, shows the result, then loads fresh data
async function run(button, action) {
  button.disabled = true;
  try {
    const text = await action();
    if (token) await refresh();
    if (text) say(text);
  } catch (error) {
    say(error.message, true);
    if (token) refresh().catch(() => {});
  }
  button.disabled = false;
}

function onSubmit(formId, action) {
  $(formId).onsubmit = event => {
    event.preventDefault();
    run(event.submitter || $(formId).querySelector("[type=submit]"), action);
  };
}

function readText(id, problem, smallest = 1) {
  const text = $(id).value.trim();
  if (text.length < smallest) { $(id).focus(); throw new Error(problem); }
  return text;
}

function readAmount(id) {
  const amount = Number($(id).value);
  if (!Number.isInteger(amount) || amount < 1) { $(id).focus(); throw new Error("Enter an amount in whole rupees."); }
  return amount;
}

// ---------- Pages ----------

function openPage(name) {
  document.querySelectorAll(".page").forEach(page => page.hidden = page.id !== "page-" + name);
  document.querySelectorAll("nav button").forEach(tab => {
    if (tab.dataset.page === name) tab.setAttribute("aria-current", "page");
    else tab.removeAttribute("aria-current");
  });
}

function showApp(loggedIn) {
  $("welcome").hidden = loggedIn;
  $("app").hidden = !loggedIn;
  $("hold-box").hidden = true;
}

function choosePerson(id) {
  openPage("pay");
  $("pay-to").value = id;
  $("amount").focus();
}

// ---------- Load and show data ----------

async function refresh() {
  const [user, wallet, limits, people, holds, statement, alerts] = await Promise.all(
    ["/user", "/wallet", "/limits", "/payees", "/holds", "/statement", "/notifications"].map(path => api("GET", path)));

  const now = new Date();
  const part = now.getHours() < 12 ? "morning" : now.getHours() < 17 ? "afternoon" : "evening";
  $("greeting").textContent = `Good ${part}, ${user.full_name || user.username}`;
  $("today").textContent = now.toLocaleString("en-IN", { weekday: "long", day: "numeric", month: "long", hour: "numeric", minute: "2-digit" });
  $("balance").textContent = rupees(wallet.balance);
  $("limit-bar").value = limits.used_today / limits.per_day * 100;
  $("limit-text").textContent = `${rupees(limits.used_today)} used of ${rupees(limits.per_day)}. One payment can be up to ${rupees(limits.per_payment)}.`;

  if (document.activeElement.form !== $("profile-form")) {
    $("full-name").value = user.full_name;
    $("city").value = user.city;
  }

  showPeople(Object.entries(people));
  showHolds(holds);
  showHistory(statement, alerts);
}

function showPeople(people) {
  const chosen = $("pay-to").value;
  $("pay-to").replaceChildren(new Option(people.length ? "Choose a person" : "Add a person first, in People", ""),
    ...people.map(([id, person]) => new Option(`${person.name} (${person.upi_id})`, id)));
  $("pay-to").value = chosen;

  $("people").replaceChildren(...people.map(([id, person]) => {
    const row = make("li");
    const details = make("div");
    details.append(make("strong", person.name), make("span", person.upi_id));
    const pay = make("button", "Pay", "second");
    pay.setAttribute("aria-label", "Pay " + person.name);
    pay.onclick = () => choosePerson(id);
    const avatar = make("span", person.name.slice(0, 1).toUpperCase(), "avatar");
    avatar.setAttribute("aria-hidden", "true");
    row.append(avatar, details, pay);
    return row;
  }));
  if (!people.length) $("people").append(make("li", "No one here yet. Add a person to start."));
}

function showHolds(holds) {
  const wasHidden = $("hold-box").hidden;
  $("hold-box").hidden = holds.length === 0;
  $("barrier").classList.toggle("drop", wasHidden && holds.length > 0);
  $("holds").replaceChildren(...holds.map(hold => {
    const box = make("div", "", "hold");
    const reasons = make("ul");
    reasons.append(...hold.reasons.map(reason => make("li", reason)));
    const cancel = make("button", "Cancel payment");
    cancel.onclick = () => run(cancel, async () => {
      await api("POST", `/payments/${hold.id}/cancel`);
      return "Payment cancelled. No money left your wallet.";
    });
    const send = make("button", "Send anyway", "second");
    send.onclick = () => run(send, async () => {
      await api("POST", `/payments/${hold.id}/approve`);
      return `${rupees(hold.amount)} sent to ${hold.payee_name}.`;
    });
    box.append(make("p", `${rupees(hold.amount)} to ${hold.payee_name} (${hold.upi_id})`), reasons, cancel, send);
    return box;
  }));
}

function showHistory(statement, alerts) {
  payments = statement.entries;
  $("total").textContent = `${payments.length} payment${payments.length === 1 ? "" : "s"}, ${rupees(statement.total_spent)} in total`;
  $("download").hidden = payments.length === 0;

  $("statement").replaceChildren(...payments.map(payment => {
    const row = make("li");
    const details = make("div");
    details.append(make("strong", payment.payee_name), make("span", when(payment.time)));
    row.append(details, make("strong", rupees(payment.amount)));
    return row;
  }));

  const spending = Object.entries(statement.spent_by_payee).sort((a, b) => b[1] - a[1]).slice(0, 5);
  $("spending").replaceChildren(...spending.map(([name, amount]) => {
    const item = make("div", "", "spend");
    const text = make("div");
    text.append(make("span", name), make("strong", rupees(amount)));
    const bar = make("i");
    bar.style.width = amount / spending[0][1] * 100 + "%";
    item.append(text, bar);
    return item;
  }));
  if (!spending.length) $("spending").append(make("p", "Your spending will show here after your first payment."));

  $("notifications").replaceChildren(...alerts.slice(0, 10).map(alert => {
    const row = make("li");
    const details = make("div");
    details.append(make("strong", alert.message.replace(/Rs (\d+)/, (all, n) => rupees(n))), make("span", when(alert.time)));
    row.append(details);
    return row;
  }));
  if (!alerts.length) $("notifications").append(make("li", "No alerts yet."));
}

// ---------- Login ----------

function readLogin() {
  const username = $("username").value.trim().toLowerCase();
  const password = $("password").value;
  if (!/^[a-z0-9]{3,20}$/.test(username)) throw new Error("Username needs 3 to 20 letters or numbers, with no spaces.");
  if (password.length < 6) throw new Error("Password needs at least 6 characters.");
  return { username, password };
}

async function login() {
  token = (await api("POST", "/auth/login", readLogin())).token;
  sessionStorage.setItem("token", token);
  $("password").value = "";
  openPage("pay");
  showApp(true);
}

function logout() {
  token = null;
  sessionStorage.removeItem("token");
  showApp(false);
}

// ---------- Buttons and forms ----------

onSubmit("login-form", login);
$("signup").onclick = event => run(event.target, async () => {
  await api("POST", "/auth/signup", readLogin());
  await login();
  return "Account created. You have ₹1,00,000 of demo money.";
});
$("logout").onclick = () => { logout(); say("You're logged out."); };

document.querySelectorAll("nav button").forEach(tab => tab.onclick = () => openPage(tab.dataset.page));
document.querySelectorAll(".quick button").forEach(button => button.onclick = () => $("amount").value = button.dataset.amount);

onSubmit("pay-form", async () => {
  const payee_id = readText("pay-to", "Choose who you're paying.");
  const result = await api("POST", "/payments", { payee_id, amount: readAmount("amount") });
  $("amount").value = "";
  if (result.status === "held") {
    $("message").hidden = true;
    scrollTo({ top: 0 });
    return;  // the hold box at the top explains everything
  }
  return `${rupees(result.amount)} sent to ${result.payee}.`;
});

onSubmit("add-money-form", async () => {
  const amount = readAmount("add-amount");
  if (amount > 50000) throw new Error("You can add up to ₹50,000 at a time.");
  await api("POST", "/wallet/add", { amount });
  $("add-amount").value = "";
  return `${rupees(amount)} added to your wallet.`;
});

onSubmit("payee-form", async () => {
  const name = readText("payee-name", "Enter the person's name.");
  const upi_id = readText("payee-upi", "Enter a UPI ID, such as name@demo.", 3).toLowerCase();
  await api("POST", "/payees", { name, upi_id });
  $("payee-form").reset();
  return `${name} added.`;
});

onSubmit("check-form", async () => {
  const upi_id = readText("check-upi", "Enter the UPI ID you want to check.", 3);
  $("check-result").textContent = "";
  const { reports } = await api("GET", "/reports/check?upi_id=" + encodeURIComponent(upi_id));
  $("check-result").className = reports ? "risky" : "safe";
  $("check-result").textContent = reports
    ? `Be careful. ${reports} ${reports === 1 ? "person has" : "people have"} reported ${upi_id}.`
    : `No reports for ${upi_id}. Still, only pay people you know.`;
});

onSubmit("report-form", async () => {
  const upi_id = readText("scam-upi", "Enter the UPI ID you want to report.", 3);
  const reason = readText("scam-reason", "Say what happened, in a few words.", 3);
  await api("POST", "/reports", { upi_id, reason });
  $("report-form").reset();
  return `${upi_id} reported. Thank you.`;
});

onSubmit("profile-form", async () => {
  await api("PUT", "/user", { full_name: $("full-name").value.trim(), city: $("city").value.trim() });
  return "Profile saved.";
});

// Saves the payments as a file that opens in Excel
$("download").onclick = () => {
  const clean = text => '"' + String(text).replace(/^[=+\-@]/, "'$&").replaceAll('"', '""') + '"';
  const rows = payments.map(p => [p.id, p.time, p.payee_name, p.upi_id, p.amount].map(clean).join(","));
  const link = make("a");
  link.href = URL.createObjectURL(new Blob(["\ufeffID,Time,Name,UPI ID,Amount\n" + rows.join("\n")], { type: "text/csv" }));
  link.download = "rukopay-statement.csv";
  link.click();
  say("Statement downloaded.");
};

if (token) { showApp(true); refresh().catch(error => say(error.message, true)); }
