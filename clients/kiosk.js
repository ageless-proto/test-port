// In-store kiosk, v1.4. Burned onto the devices in 60 shops.
const BASE = window.BEANPOST_URL;

async function lookup(id) {
  const res = await fetch(`${BASE}/customers/${id}`);
  if (!res.ok) return showOffline();
  const body = await res.json();
  if (body.error) return showSignup();
  showWelcome(body.name, "phone" in body);
}

async function lookupByEmail(email) {
  const res = await fetch(`${BASE}/customers?email=${encodeURIComponent(email)}`);
  const [first] = await res.json();
  return first ? lookup(first.id) : showSignup();
}
