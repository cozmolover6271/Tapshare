p = 'app/src/main/java/com/tapdrop/MainActivity.kt'
s = open(p, encoding='utf-8').read()

def rep(old, new):
    global s
    if s.count(old) != 1:
        raise SystemExit('PATCH FAILED at: ' + old)
    s = s.replace(old, new)

rep('private var wireless = false', '''private var wireless = false
private var hold = false
private var contact: Uri? = null
private val autoName get() = prefs.getString("autoName", null)''')

# Disconnect button
rep('box.addView(flow, 1)', '''flow.addView(button("Disconnect", "text") {
  val old = peer
  if (old == null) say("Not connected") else {
    hold = true; peer = null; showPeers(); say("Disconnected")
    nearby.sendPayload(old, Payload.fromBytes("bye".toByteArray()))
    handler.postDelayed({ nearby.disconnectFromEndpoint(old) }, 400)
  }
})
box.addView(flow, 1)''')
rep('if (s == "ping") return', '''if (s == "ping") return
if (s == "bye") { hold = true; return }''')
rep('say("Disconnected. Reconnecting to $n…")', 'say("Disconnected from $n")')
rep('startWireless(); redial = name', 'hold = false; startWireless(); redial = name')
rep('if (w == wireless) return', '''if (w == wireless) return
hold = false''')
rep('if (e == peer || sending) return', '''if (e == peer || sending) return
if (force) hold = false''')

# Only connect on its own to the phone picked in Settings
rep('if (peer == null && !connecting() && (n == redial || (auto && n == lastName && me > n))) dial(e, false)',
    'if (!hold && peer == null && !connecting() && (n == redial || (n == autoName && me > n))) dial(e, false)')
rep('if (auto && n != null && e != null && (me > n || tick % 2 == 0)) dial(e, false)',
    '''val target = air.entries.firstOrNull { it.value == autoName }
if (!hold && target != null && (me > target.value || tick % 2 == 0)) dial(target.key, false)''')
rep('(i.endpointName != lastName || !trust)', '(i.endpointName != autoName || !trust)')

# Auto connect section in Settings
rep('toggle("Reconnect automatically", "Keep redialing the last phone if the link drops", "auto", true),', '')
rep('section("Feedback",', '''val choices = (air.values + listOfNotNull(autoName)).distinct()
section("Auto connect",
  row("Off", if (autoName == null) "Selected ✓" else "Never connect on its own", null) {
    prefs.edit().remove("autoName").apply(); renderSettings()
  },
  *choices.map { n ->
    row(pretty(n), if (n == autoName) "Selected ✓" else "Tap to auto connect", null) {
      prefs.edit().putString("autoName", n).apply(); hold = false; renderSettings()
    }
  }.toTypedArray(),
  row("Don't see a phone?", "Open Flow mode on both, then come back here", null, null))
section("Feedback",''')

# Contacts (.vcf)
rep('reveal = { warpIn(image, text, saved != null) }', '''val vcf = saved != null && (m.optString("name").endsWith(".vcf", true) || m.optString("mime").contains("vcard"))
reveal = { contact = if (vcf) saved else null; warpIn(image, text, saved != null) }''')
rep('if (prefs.getBoolean("notify", true)) notifyReceived() }', '''if (prefs.getBoolean("notify", true)) notifyReceived() }
contact?.let {
  open = Intent(Intent.ACTION_VIEW).setDataAndType(it, "text/x-vcard").addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
  contact = null
}''')
rep('Tap it to open the folder', 'Tap it to open')

# ---- Cleaner UI ----
import re

def cut(pattern):
    global s
    s, n = re.subn(pattern, '', s, flags=re.S)
    if n != 1:
        raise SystemExit('PATCH FAILED at: ' + pattern)

# small spinning reconnect arrow under the description, on the right
cut(r'flow\.addView\(button\("Reconnect", "tonal"\) \{.*?redial = name\s*\}\)')
rep('peers = LinearLayout(this)', '''val again = LinearLayout(this).apply { gravity = Gravity.END }
var spin: View? = null
spin = icon("\u21BB") {
  spin?.animate()?.rotationBy(360f)?.setDuration(600)?.start()
  val name = lastName
  hold = false; startWireless(); redial = name
}
again.addView(spin, LinearLayout.LayoutParams(dp(48), dp(48)))
flow.addView(again)
peers = LinearLayout(this)''')
rep('flow.addView(button("Disconnect", "text")', 'flow.addView(button("Disconnect", "tonal")')

# big arrow instead of the "swipe up" text
rep('label.text = words', '''val hint = words.startsWith("Choose something")
label.textSize = if (hint) 72f else 18f
label.text = if (hint) "\u2191" else words
card.minimumHeight = dp(220)''')
s = s.replace(r'"\nSwipe up to send"', r'"\n\u2191"')

# plus button replaces the choose and clear buttons
cut(r'box\.addView\(button\("Choose photo or file".*?, 1\)\s*\}\)')
cut(r'box\.addView\(button\("Clear", "text"\) \{ clear\(\) \}\)')
rep('box.addView(input)', '''box.addView(input)
input.visibility = View.GONE''')
rep('confirm.visibility = if (t.isNullOrBlank()) View.GONE else View.VISIBLE',
    '''confirm.visibility = if (t.isNullOrBlank()) View.GONE else View.VISIBLE
if (!t.isNullOrBlank()) input.visibility = View.VISIBLE''')
rep('private fun clear() {', '''private fun clear() {
input.visibility = View.GONE''')
rep('settings = role(FrameLayout(this).apply', '''val menu = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; visibility = View.GONE }
var plus: View? = null
fun showMenu(show: Boolean) {
  menu.visibility = if (show) View.VISIBLE else View.GONE
  if (show) { menu.alpha = 0f; menu.translationY = dp(20).toFloat(); menu.animate().alpha(1f).translationY(0f).setDuration(200).start() }
  plus?.animate()?.rotation(if (show) 45f else 0f)?.setDuration(200)?.start()
}
menu.addView(button("File", "filled") {
  showMenu(false)
  startActivityForResult(Intent(Intent.ACTION_OPEN_DOCUMENT).setType("*/*").addCategory(Intent.CATEGORY_OPENABLE), 1)
})
menu.addView(button("Text", "filled") {
  showMenu(false)
  input.visibility = View.VISIBLE; input.requestFocus()
  (getSystemService(INPUT_METHOD_SERVICE) as android.view.inputmethod.InputMethodManager).showSoftInput(input, 0)
})
menu.addView(button("Clear", "tonal") { showMenu(false); clear() })
plus = icon("+") { showMenu(menu.visibility != View.VISIBLE) }
(plus as TextView).textSize = 32f
root.addView(menu, FrameLayout.LayoutParams(dp(150), -2, Gravity.BOTTOM or Gravity.END).apply { setMargins(0, 0, dp(20), dp(164)) })
root.addView(plus, FrameLayout.LayoutParams(dp(64), dp(64), Gravity.BOTTOM or Gravity.END).apply { setMargins(0, 0, dp(20), dp(92)) })
settings = role(FrameLayout(this).apply''')

# shorter description
s, n = re.subn(r'text = "Connect to a phone once, then keep sharing\..*?"\n', 'text = "Tap a phone to connect, then swipe up on the box to send."\n', s)
if n != 1:
    raise SystemExit('PATCH FAILED at: description')

open(p, 'w', encoding='utf-8').write(s)
