import os, re
p = 'app/src/main/java/com/tapdrop/MainActivity.kt'
s = open(p, encoding='utf-8', errors='surrogatepass').read()
DRY = bool(os.environ.get('DRYRUN'))

def bal(txt):
    return txt.count('{') - txt.count('}')

def check_delta(label, b0, b1):
    if b1 != b0:
        print(f'BRACE DELTA {b1 - b0:+d} at: {label[:70]}')

def rep(old, new):
    global s
    if s.count(old) != 1:
        if DRY:
            print('DRYRUN skipped:', old[:70]); return
        raise SystemExit('PATCH FAILED at: ' + old[:90])
    b0 = bal(s)
    s = s.replace(old, new)
    check_delta(old, b0, bal(s))

def rx(pattern, new, flags=re.S):
    global s
    b0 = bal(s)
    s, n = re.subn(pattern, lambda m: new, s, count=1, flags=flags)
    if n != 1:
        if DRY:
            print('DRYRUN skipped:', pattern[:70]); return
        raise SystemExit('PATCH FAILED at: ' + pattern[:90])
    check_delta(pattern, b0, bal(s))

def replace_fn(name, new_code):
    global s
    m = re.search(rf'(?m)^([ \t]*)private\s+fun\s+{name}\s*\([^)]*\)\s*\{{', s)
    if not m:
        if DRY:
            print('DRYRUN skipped fn:', name); return
        raise SystemExit(f'PATCH FAILED at fn: {name}')
    start = m.start()
    depth = 0
    end = None
    for i in range(m.end() - 1, len(s)):
        if s[i] == '{':
            depth += 1
        elif s[i] == '}':
            depth -= 1
            if depth == 0:
                end = i + 1
                if end < len(s) and s[end] == '\n':
                    end += 1
                break
    if end is None:
        raise SystemExit(f'PATCH FAILED finding end of fn: {name}')
    b0 = bal(s)
    s = s[:start] + new_code + s[end:]
    check_delta(f'fn:{name}', b0, bal(s))

# ---------- Smoke, and a layer that paints the new background as the smoke passes ----------
rep('class MainActivity : Activity() {', '''class Smoke(c: Context) : View(c) {
  private class P(val angle: Float, val dist: Float, val size: Float, val delay: Float, val shader: RadialGradient)
  private var ps: List<P> = emptyList()
  private var start = 0L
  private val paint = Paint(Paint.ANTI_ALIAS_FLAG)
  fun burst(colors: IntArray) {
    val r = java.util.Random()
    ps = List(56) {
      val col = colors[it % colors.size]
      P(90f + r.nextFloat() * 90f, 1.0f + r.nextFloat() * 0.6f, 0.5f + r.nextFloat() * 0.7f, r.nextFloat() * 0.2f,
        RadialGradient(0f, 0f, 1f, intArrayOf(col, Color.argb(120, Color.red(col), Color.green(col), Color.blue(col)), Color.TRANSPARENT),
          floatArrayOf(0f, 0.55f, 1f), Shader.TileMode.CLAMP))
    }
    start = SystemClock.uptimeMillis(); invalidate()
  }
  override fun onDraw(cv: Canvas) {
    if (ps.isEmpty()) return
    val t = (SystemClock.uptimeMillis() - start) / 2600f
    if (t >= 1f) { ps = emptyList(); return }
    val w = width.toFloat(); val h = height.toFloat()
    val reach = Math.hypot(w.toDouble(), h.toDouble()).toFloat()
    for (q in ps) {
      val k = ((t - q.delay) / (1f - q.delay)).coerceIn(0f, 1f)
      if (k <= 0f) continue
      val rad = reach * q.size * 0.3f * (0.3f + k)
      val a = Math.toRadians(q.angle.toDouble())
      val x = w + Math.cos(a).toFloat() * reach * q.dist * k
      val y = Math.sin(a).toFloat() * reach * q.dist * k
      paint.shader = q.shader
      paint.alpha = (255f * minOf(1f, k * 5f) * minOf(1f, (1f - k) * 6f) * 0.55f).toInt()
      cv.save(); cv.translate(x, y); cv.scale(rad, rad); cv.drawCircle(0f, 0f, 1f, paint); cv.restore()
    }
    postInvalidateOnAnimation()
  }
}

class Reveal(c: Context) : View(c) {
  private var color = 0
  private var r = 0f
  private val paint = Paint()
  fun show(col: Int, radius: Float) { color = col; r = radius; invalidate() }
  fun hide() { r = 0f; invalidate() }
  override fun onDraw(cv: Canvas) {
    if (r <= 1f) return
    paint.shader = RadialGradient(width.toFloat(), 0f, r, intArrayOf(color, color, Color.TRANSPARENT), floatArrayOf(0f, 0.88f, 1f), Shader.TileMode.CLAMP)
    cv.drawRect(0f, 0f, width.toFloat(), height.toFloat(), paint)
  }
}

class MainActivity : Activity() {''')

# the page keeps one fixed name, so layers can sit underneath it
rep('root.addView(ScrollView(this).apply { addView(box) }, FrameLayout.LayoutParams(-1, -1).apply { bottomMargin = dp(76) })',
    '''pageView = ScrollView(this).apply { addView(box) }
              root.addView(pageView, FrameLayout.LayoutParams(-1, -1).apply { bottomMargin = dp(76) })''')
s = s.replace('root.getChildAt(1)', 'pageView')
rep('root.addView(settings, FrameLayout.LayoutParams(-1, -1))', '''root.addView(settings, FrameLayout.LayoutParams(-1, -1))
bgReveal = Reveal(this); smoke = Smoke(this)
reveal2 = Reveal(this); smoke2 = Smoke(this)
bgReveal.translationZ = dp(1).toFloat()
smoke.translationZ = dp(12).toFloat()
reveal2.translationZ = dp(1).toFloat()
smoke2.translationZ = dp(12).toFloat()
root.addView(bgReveal, FrameLayout.LayoutParams(-1, -1))
root.addView(smoke, FrameLayout.LayoutParams(-1, -1))
settings.addView(reveal2, FrameLayout.LayoutParams(-1, -1))
settings.addView(smoke2, FrameLayout.LayoutParams(-1, -1))''')

# ---------- Theme change travels across the screen with the smoke ----------
replace_fn('applyTheme', '''private lateinit var pageView: ScrollView
private var themeReady = false
private lateinit var smoke: Smoke
private lateinit var smoke2: Smoke
private lateinit var bgReveal: Reveal
private lateinit var reveal2: Reveal
private var themeAnim: android.animation.ValueAnimator? = null

private fun blend(a: Pal, b: Pal, t: Float): Pal {
  fun m(x: Int, y: Int) = Tones.mix(x, y, t)
  return Pal(b.dark, m(a.bg, b.bg), m(a.sc, b.sc), m(a.sch, b.sch), m(a.schh, b.schh), m(a.on, b.on), m(a.onv, b.onv),
    m(a.pri, b.pri), m(a.onPri, b.onPri), m(a.priC, b.priC), m(a.onPriC, b.onPriC), m(a.secC, b.secC), m(a.onSecC, b.onSecC), m(a.line, b.line))
}

private fun isChangingTag(t: Any?): Boolean =
  t is String && t != "root" && t != "settings" && t != "status" && t != "desc" && t != "muted" && t != "ver"

private fun themed(v: View, out: ArrayList<View>) {
  if (v is Smoke || v is Reveal) return
  if (isChangingTag(v.tag)) out.add(v)
  if (v is ViewGroup) for (i in 0 until v.childCount) themed(v.getChildAt(i), out)
}

private fun applySmokeZ(container: View) {
  val smokeZ = dp(12).toFloat()
  val frontZ = dp(18).toFloat()
  fun walkZ(v: View) {
    if (v === root || v === settings || v === pageView || v is Smoke || v is Reveal) {
      if (v is ViewGroup) for (i in 0 until v.childCount) walkZ(v.getChildAt(i))
      return
    }
    if (isChangingTag(v.tag)) {
      if (v.translationZ >= smokeZ) v.translationZ = 0f
    } else {
      if (v.translationZ < frontZ) v.translationZ = frontZ
    }
    if (v is ViewGroup) for (i in 0 until v.childCount) walkZ(v.getChildAt(i))
  }
  walkZ(container)
}

private fun applyTheme() {
  val to = computePal()
  themeAnim?.end()
  applySmokeZ(root)
  if (settingsOpen) applySmokeZ(settings)
  if (!themeReady || root.width == 0) { themeReady = true; pal = to; applyFrame(); showPeers(); return }
  val from = pal
  val views = ArrayList<View>(); themed(root, views)
  if (settingsOpen) themed(settings, views)
  val reach = Math.hypot(root.width.toDouble(), root.height.toDouble()).toFloat()
  val front = reach * 1.45f
  val total = 1700f; val afterPass = 180f; val fade = 260f
  val base = IntArray(2); root.getLocationInWindow(base)
  val delays = FloatArray(views.size) {
    val v = views[it]; val at = IntArray(2); v.getLocationInWindow(at)
    val cx = at[0] - base[0] + v.width / 2f; val cy = at[1] - base[1] + v.height / 2f
    val arrival = (Math.hypot((root.width - cx).toDouble(), cy.toDouble()).toFloat() / front).coerceAtMost(1f) * total
    arrival + afterPass
  }
  val last = FloatArray(views.size) { -1f }
  val burst = intArrayOf(to.pri, to.priC, to.secC, Tones.mix(to.pri, Color.WHITE, 0.4f))
  smoke.burst(burst); smoke2.burst(burst)
  themeAnim = android.animation.ValueAnimator.ofFloat(0f, total + afterPass + fade + 200f).apply {
    duration = (total + afterPass + fade + 200f).toLong()
    interpolator = android.view.animation.LinearInterpolator()
    addUpdateListener {
      val ms = it.animatedValue as Float
      val rad = front * (ms / total).coerceAtMost(1f)
      bgReveal.show(to.bg, rad); if (settingsOpen) reveal2.show(to.bg, rad)
      for (i in views.indices) {
        if (ms < delays[i]) continue
        val k = ((ms - delays[i]) / fade).coerceIn(0f, 1f)
        if (k != last[i]) { last[i] = k; pal = blend(from, to, k); restyle(views[i]) }
      }
      pal = from
    }
    addListener(object : android.animation.AnimatorListenerAdapter() {
      override fun onAnimationEnd(a: android.animation.Animator) {
        pal = to; applyFrame(); bgReveal.hide(); reveal2.hide(); showPeers(); if (settingsOpen) renderSettings()
      }
    })
    start()
  }
}

private fun applyFrame() {
  applySmokeZ(root)
  if (settingsOpen) applySmokeZ(settings)
}''')
s = re.sub(r'walk\(root\)\s*showPeers\(\)', 'walk(root)', s, count=1)
rep('segmented(listOf("System", "Light", "Dark"), mode) { prefs.edit().putInt("mode", it).apply(); applyTheme(); renderSettings() },',
    'segmented(listOf("System", "Light", "Dark"), mode) { prefs.edit().putInt("mode", it).apply(); applyTheme() },')
rep('setOnClickListener { prefs.edit().putInt("accent", a).apply(); applyTheme(); renderSettings() }', '''setOnClickListener { v ->
                    prefs.edit().putInt("accent", a).apply(); applyTheme()
                    v.animate().scaleX(1.3f).scaleY(1.3f).setDuration(140).withEndAction {
                      v.animate().scaleX(1f).scaleY(1f).setDuration(320).setInterpolator(android.view.animation.OvershootInterpolator(3f)).start()
                    }.start()
                  }''')

# ---------- Sliding thumb for System / Light / Dark theme pills ----------
rep('private fun segmented(opts: List<String>, sel: Int, pick: (Int) -> Unit): LinearLayout {',
    'private fun segmented(opts: List<String>, sel: Int, pick: (Int) -> Unit): View {')
rep('val last = opts.size - 1', '''val last = opts.size - 1
              val segs = ArrayList<TextView>()
              val slider = FrameLayout(this)
              val thumb = View(this).apply {
                background = GradientDrawable().apply {
                  setColor(pal.pri)
                  cornerRadius = dp(22).toFloat()
                }
              }
              slider.addView(thumb, FrameLayout.LayoutParams(0, dp(44)))
              fun slideSeg(idx: Int, animate: Boolean) {
                if (segs.isEmpty()) return
                val target = segs[idx.coerceIn(0, segs.size - 1)]
                val applyPos = {
                  val tx = target.left.toFloat()
                  val tw = target.width.toFloat()
                  if (tw > 0f) {
                    val lp = thumb.layoutParams as FrameLayout.LayoutParams
                    lp.width = tw.toInt()
                    thumb.layoutParams = lp
                    if (animate) {
                      thumb.animate().cancel()
                      thumb.animate().translationX(tx).setDuration(320)
                        .setInterpolator(android.view.animation.PathInterpolator(0.2f, 0f, 0f, 1f)).start()
                    } else {
                      thumb.translationX = tx
                    }
                  }
                }
                if (target.width > 0) applyPos() else target.post { applyPos() }
              }
              fun pill(sel: Int) {
                for ((k, seg) in segs.withIndex()) {
                  val bg = seg.background as? GradientDrawable ?: continue
                  val from = bg.color?.defaultColor ?: pal.schh
                  val to = if (k == sel) pal.pri else pal.schh
                  android.animation.ValueAnimator.ofObject(android.animation.ArgbEvaluator(), from, to).apply {
                    duration = 350; addUpdateListener { bg.setColor(it.animatedValue as Int) }; start()
                  }
                  seg.setTextColor(if (k == sel) pal.onPri else pal.onv)
                }
                slideSeg(sel, true)
                segs[sel].animate().scaleX(1.08f).scaleY(1.08f).setDuration(120).withEndAction {
                  segs[sel].animate().scaleX(1f).scaleY(1f).setDuration(300).setInterpolator(android.view.animation.OvershootInterpolator(3f)).start()
                }.start()
              }''')
rep('setOnClickListener { pick(i) }', 'setOnClickListener { pill(i); pick(i) }')
rep('g.addView(t, LinearLayout.LayoutParams(0, dp(44), 1f).apply { if (i > 0) leftMargin = dp(2) })',
    '''segs.add(t)
                g.addView(t, LinearLayout.LayoutParams(0, dp(44), 1f).apply { if (i > 0) leftMargin = dp(2) })
                if (i == last) {
                  val wrap = FrameLayout(this).apply { setPadding(0, dp(8), 0, dp(8)) }
                  wrap.addView(slider, FrameLayout.LayoutParams(-1, dp(44)))
                  g.setPadding(0, 0, 0, 0)
                  wrap.addView(g, FrameLayout.LayoutParams(-1, dp(44)))
                  wrap.post { slideSeg(sel, false) }
                  return wrap
                }''')

# ---------- Sliding indicator across Color swatches ----------
rep('private fun swatches(): HorizontalScrollView {', '''private var swatchRing: View? = null
            private fun swatches(): HorizontalScrollView {''')
rep('strip.addView(dot, LinearLayout.LayoutParams(dp(48), dp(48)).apply { rightMargin = dp(12) })',
    '''val slot = FrameLayout(this)
                slot.addView(dot, FrameLayout.LayoutParams(dp(48), dp(48)))
                if (a == cur) {
                  val ring = View(this).apply {
                    background = GradientDrawable().apply {
                      shape = GradientDrawable.OVAL
                      setColor(Color.TRANSPARENT)
                      setStroke(dp(3), pal.on)
                    }
                    isClickable = false
                  }
                  swatchRing = ring
                  slot.addView(ring, FrameLayout.LayoutParams(dp(48), dp(48)))
                }
                dot.setOnClickListener { v ->
                  val r = swatchRing
                  if (r != null && r.parent is ViewGroup) {
                    val curSlot = r.parent as ViewGroup
                    val nextSlot = v.parent as ViewGroup
                    val dx = (nextSlot.left - curSlot.left).toFloat()
                    (curSlot as? ViewGroup)?.removeView(r)
                    nextSlot.addView(r, FrameLayout.LayoutParams(dp(48), dp(48)))
                    r.translationX = -dx
                    r.animate().translationX(0f).setDuration(340)
                      .setInterpolator(android.view.animation.PathInterpolator(0.2f, 0f, 0f, 1f)).start()
                  }
                  prefs.edit().putInt("accent", a).apply(); applyTheme()
                  v.animate().scaleX(1.3f).scaleY(1.3f).setDuration(140).withEndAction {
                    v.animate().scaleX(1f).scaleY(1f).setDuration(320).setInterpolator(android.view.animation.OvershootInterpolator(3f)).start()
                  }.start()
                }
                strip.addView(slot, LinearLayout.LayoutParams(dp(48), dp(48)).apply { rightMargin = dp(12) })''')

# ---------- Sliding bottom tab indicator (Tap to share <-> Flow mode) ----------
rep('for (b2 in listOf(tapTab, airTab)) bar.addView(b2, LinearLayout.LayoutParams(0, dp(52), 1f).apply { setMargins(dp(4), dp(8), dp(4), 0) })',
    '''val tabTrack = FrameLayout(this)
              val tabPill = View(this).apply {
                background = GradientDrawable().apply {
                  setColor(pal.secC)
                  cornerRadius = dp(26).toFloat()
                }
              }
              tabTrack.addView(tabPill, FrameLayout.LayoutParams(0, dp(52)))
              val tabRow = LinearLayout(this)
              for (b2 in listOf(tapTab, airTab)) {
                b2.setBackgroundColor(Color.TRANSPARENT)
                tabRow.addView(b2, LinearLayout.LayoutParams(0, dp(52), 1f).apply { setMargins(dp(4), 0, dp(4), 0) })
              }
              tabTrack.addView(tabRow, FrameLayout.LayoutParams(-1, dp(52)))
              bar.addView(tabTrack, LinearLayout.LayoutParams(-1, dp(52)).apply { topMargin = dp(8) })
              tabTrack.post {
                val active = if (wireless) airTab else tapTab
                val lp = tabPill.layoutParams as FrameLayout.LayoutParams
                lp.width = active.width
                tabPill.layoutParams = lp
                tabPill.translationX = active.left.toFloat()
              }''')
rep('val hit = if (w) airTab else tapTab',
    '''val hit = if (w) airTab else tapTab
              val barParent = (root.findViewWithTag<View>("bar") as? ViewGroup)?.getChildAt(0) as? FrameLayout
              val pillView = barParent?.getChildAt(0)
              if (pillView != null && hit.width > 0) {
                val lp = pillView.layoutParams as FrameLayout.LayoutParams
                lp.width = hit.width
                pillView.layoutParams = lp
                pillView.animate().cancel()
                pillView.animate().translationX(hit.left.toFloat()).setDuration(360)
                  .setInterpolator(android.view.animation.PathInterpolator(0.2f, 0f, 0f, 1f)).start()
              }''')

# ---------- Plus menu: no clipping, and it animates closed ----------
rep('root.addView(menu, FrameLayout.LayoutParams(-2, -2, Gravity.BOTTOM or Gravity.END).apply { setMargins(0, 0, dp(20), dp(168)) })',
    '''menu.gravity = Gravity.END or Gravity.BOTTOM; menu.setPadding(0, 0, dp(20), dp(168))
menu.clipChildren = false; menu.clipToPadding = false
root.addView(menu, FrameLayout.LayoutParams(-1, -1))''')
rep('menu.animate().alpha(0f).setDuration(150).withEndAction { if (!menuOpen) menu.visibility = View.GONE }.start()',
    '''for (i in 0 until menu.childCount) menu.getChildAt(i).animate().alpha(0f).translationY(dp(20).toFloat()).scaleX(0.6f).scaleY(0.6f)
    .setStartDelay(i * 40L).setDuration(220).setInterpolator(android.view.animation.AccelerateInterpolator()).start()
  menu.postDelayed({ if (!menuOpen) menu.visibility = View.GONE }, 380)''')

# ---------- Animations everywhere else ----------
rep('private fun say(s: String) = runOnUiThread { status.text = s }', '''private fun say(s: String) = runOnUiThread {
              if (status.text.toString() != s) {
                status.animate().cancel()
                status.animate().alpha(0f).translationY(-dp(6).toFloat()).setDuration(90).withEndAction {
                  status.text = s; status.translationY = dp(6).toFloat()
                  status.animate().alpha(1f).translationY(0f).setDuration(220).setInterpolator(android.view.animation.DecelerateInterpolator()).start()
                }.start()
              }
            }''')
rep('setContentView(root)', 'setContentView(root)\nroot.post { entrance() }')
rep('item.setOnLongClickListener { phoneMenu(ep, item); true }', '''item.setOnLongClickListener { phoneMenu(ep, item); true }
              if (popped.add(ep)) {
                item.scaleX = 0f; item.scaleY = 0f
                item.animate().scaleX(1f).scaleY(1f).setDuration(450).setInterpolator(android.view.animation.OvershootInterpolator(2.5f)).start()
              }''')
rep('air.clear(); names.clear();', 'air.clear(); names.clear(); popped.clear();')

# ---------- Ripples start tiny and grow (open button) ----------
rep('float w = max(res.x, res.y) * 0.07;', 'float w = max(res.x, res.y) * (0.004 + 0.075 * t);')
rep('float env = exp(-(x * x) / (2.0 * w * w)) * (1.0 - t);', 'float env = exp(-(x * x) / (2.0 * w * w)) * min(1.0, t * 8.0) * (1.0 - t);')

# ---------- Plus menu File button: ripple + expanding morph keeping icon visible ~0.5s longer ----------
rep('setOnClickListener { showMenu(false); act() }', 'setOnClickListener { grabAt(it); showMenu(false); expandPicker() }')
rx(r'startActivityForResult\(Intent\(Intent\.ACTION_OPEN_DOCUMENT\)\.setType\("\*/\*"\)\.addCategory\(Intent\.CATEGORY_OPENABLE\), 1\)\s*\}\s*item\(',
   'expandPicker()\n}\nitem(')
rep('private fun fileName(u: Uri): String {', '''private val menuAt = IntArray(4)
private var pickerMorph: FrameLayout? = null
private var pickerBadge: TextView? = null
private var pl = 0f; private var pt = 0f; private var pr = 0f; private var pb = 0f; private var prad = 0f

private fun grabAt(v: View) { v.getLocationInWindow(menuAt); menuAt[2] = v.width; menuAt[3] = v.height }

private fun rippleFrom(cx: Float, cy: Float) {
  buzz()
  if (Build.VERSION.SDK_INT < 33) return
  val w = if (root.width > 0) root.width.toFloat() else resources.displayMetrics.widthPixels.toFloat()
  val h = if (root.height > 0) root.height.toFloat() else resources.displayMetrics.heightPixels.toFloat()
  val shader = RuntimeShader("""
    uniform shader img; uniform float2 res; uniform float2 c; uniform float t; uniform float amp;
    half4 main(float2 p) {
      float2 d = p - c;
      float len = length(d);
      float x = len - t * max(res.x, res.y) * 1.3;
      float w = max(res.x, res.y) * (0.004 + 0.075 * t);
      float env = exp(-(x * x) / (2.0 * w * w)) * min(1.0, t * 8.0) * (1.0 - t);
      half4 col = img.eval(p - d / max(len, 0.001) * env * amp);
      col.rgb += half3(0.2, 0.17, 0.3) * env * col.a;
      return col;
    }""")
  shader.setFloatUniform("res", w, h)
  shader.setFloatUniform("c", cx, cy)
  shader.setFloatUniform("amp", dp(50).toFloat())
  android.animation.ValueAnimator.ofFloat(0f, 1f).apply {
    duration = 900
    addUpdateListener {
      shader.setFloatUniform("t", it.animatedValue as Float)
      root.setRenderEffect(RenderEffect.createRuntimeShaderEffect(shader, "img"))
    }
    addListener(object : android.animation.AnimatorListenerAdapter() {
      override fun onAnimationEnd(a: android.animation.Animator) { root.setRenderEffect(null) }
    })
    start()
  }
}

private fun expandPicker() {
  val base = IntArray(2); root.getLocationInWindow(base)
  val bw = if (menuAt[2] > 0) menuAt[2] else dp(52)
  val bh = if (menuAt[3] > 0) menuAt[3] else dp(52)
  val cx = menuAt[0] - base[0] + bw / 2f
  val cy = menuAt[1] - base[1] + bh / 2f
  root.post { rippleFrom(cx, cy) }

  var badge = pickerBadge
  val overlay = pickerMorph ?: FrameLayout(this).apply {
    elevation = dp(40).toFloat()
    translationZ = dp(40).toFloat()
    val tv = TextView(this@MainActivity).apply {
      text = "\U0001F4C4"
      textSize = 26f
      gravity = Gravity.CENTER
    }
    badge = tv
    pickerBadge = tv
    addView(tv, FrameLayout.LayoutParams(dp(56), dp(56), Gravity.CENTER))
    pickerMorph = this
    root.addView(this, FrameLayout.LayoutParams(-1, -1))
  }
  overlay.background = GradientDrawable().apply {
    setColor(pal.sc)
    cornerRadius = bh / 2f
  }
  badge?.apply {
    setTextColor(pal.onSecC)
    alpha = 1f
    scaleX = 1f
    scaleY = 1f
  }
  overlay.alpha = 0.96f
  overlay.visibility = View.VISIBLE

  val w = if (root.width > 0) root.width.toFloat() else resources.displayMetrics.widthPixels.toFloat()
  val h = if (root.height > 0) root.height.toFloat() else resources.displayMetrics.heightPixels.toFloat()
  val left = cx - bw / 2f
  val top = cy - bh / 2f
  val btn = floatArrayOf(left, top, left + bw, top + bh, bh / 2f)
  val full = floatArrayOf(0f, 0f, w, h, dp(24).toFloat())

  overlay.clipToOutline = true
  overlay.outlineProvider = object : ViewOutlineProvider() {
    override fun getOutline(v: View, o: Outline) { o.setRoundRect(pl.toInt(), pt.toInt(), pr.toInt(), pb.toInt(), prad) }
  }

  android.animation.ValueAnimator.ofFloat(0f, 1f).apply {
    duration = 1020
    interpolator = android.view.animation.PathInterpolator(0.2f, 0f, 0f, 1f)
    addUpdateListener {
      val t = it.animatedValue as Float
      pl = btn[0] + (full[0] - btn[0]) * t
      pt = btn[1] + (full[1] - btn[1]) * t
      pr = btn[2] + (full[2] - btn[2]) * t
      pb = btn[3] + (full[3] - btn[3]) * t
      prad = btn[4] + (full[4] - btn[4]) * t
      overlay.invalidateOutline()
      badge?.alpha = if (t < 0.55f) 1f else (1f - (t - 0.55f) / 0.45f).coerceIn(0f, 1f)
    }
    addListener(object : android.animation.AnimatorListenerAdapter() {
      override fun onAnimationEnd(an: android.animation.Animator) {
        val go = Intent(Intent.ACTION_OPEN_DOCUMENT).setType("*/*").addCategory(Intent.CATEGORY_OPENABLE)
        try { startActivityForResult(go, 1) } catch (e: Exception) {}
        overlay.animate().alpha(0f).setDuration(220).withEndAction {
          overlay.visibility = View.GONE
          overlay.clipToOutline = false
        }.start()
      }
    })
    start()
  }
}

private fun fileName(u: Uri): String {''')

# ---------- Settings morphs out of the gear button (brace-safe replacement) ----------
rep(r'head.addView(icon("\u2699\uFE0E") { openSettings() }, LinearLayout.LayoutParams(dp(52), dp(52)))',
    r'''gear = icon("\u2699\uFE0E") { openSettings() }
              head.addView(gear, LinearLayout.LayoutParams(dp(52), dp(52)))''')

replace_fn('openSettings', '')
replace_fn('closeSettings', '''private lateinit var gear: View
private var settingsIconBadge: TextView? = null
private var sl = 0f; private var st = 0f; private var sr = 0f; private var sb = 0f; private var srad = 0f
private val popped = HashSet<String>()

private fun staggerSettings() {
  for (i in 0 until settingsList.childCount) {
    val c = settingsList.getChildAt(i)
    c.alpha = 0f; c.translationY = dp(36).toFloat()
    c.animate().alpha(1f).translationY(0f).setStartDelay(60L * i + 540).setDuration(420)
      .setInterpolator(android.view.animation.DecelerateInterpolator(2f)).start()
  }
}

private fun entrance() {
  val box = pageView.getChildAt(0) as LinearLayout
  for (i in 0 until box.childCount) {
    val c = box.getChildAt(i)
    c.alpha = 0f; c.translationY = dp(30).toFloat()
    c.animate().alpha(1f).translationY(0f).setStartDelay(70L * i).setDuration(450)
      .setInterpolator(android.view.animation.DecelerateInterpolator(2f)).start()
  }
}

private fun openSettings() {
  renderSettings(); staggerSettings()
  settingsOpen = true
  settings.visibility = View.VISIBLE; settings.alpha = 1f; settings.translationY = 0f
  morphSettings(true)
}

private fun closeSettings() { settingsOpen = false; morphSettings(false) }

private fun morphSettings(opening: Boolean) {
  val g = IntArray(2); gear.getLocationInWindow(g)
  val b = IntArray(2); root.getLocationInWindow(b)
  val gl = (g[0] - b[0]).toFloat(); val gt = (g[1] - b[1]).toFloat()
  val btn = floatArrayOf(gl, gt, gl + gear.width, gt + gear.height, gear.width / 2f)
  val full = floatArrayOf(0f, 0f, root.width.toFloat(), root.height.toFloat(), 0f)
  val a = if (opening) btn else full
  val z = if (opening) full else btn
  val content = (0 until settings.childCount).map { settings.getChildAt(it) }.firstOrNull { it is ScrollView }
  val badge = settingsIconBadge ?: TextView(this).apply {
    text = "\u2699\uFE0E"
    textSize = 26f
    gravity = Gravity.CENTER
    translationZ = dp(35).toFloat()
    settingsIconBadge = this
    settings.addView(this, FrameLayout.LayoutParams(dp(56), dp(56), Gravity.CENTER))
  }
  badge.setTextColor(pal.onSecC)
  badge.visibility = if (opening) View.VISIBLE else View.GONE
  badge.alpha = if (opening) 1f else 0f
  content?.alpha = if (opening) 0f else 1f
  settings.clipToOutline = true
  settings.outlineProvider = object : ViewOutlineProvider() {
    override fun getOutline(v: View, o: Outline) { o.setRoundRect(sl.toInt(), st.toInt(), sr.toInt(), sb.toInt(), srad) }
  }
  android.animation.ValueAnimator.ofFloat(0f, 1f).apply {
    duration = 1020
    interpolator = android.view.animation.PathInterpolator(0.2f, 0f, 0f, 1f)
    addUpdateListener {
      val t = it.animatedValue as Float
      sl = a[0] + (z[0] - a[0]) * t; st = a[1] + (z[1] - a[1]) * t
      sr = a[2] + (z[2] - a[2]) * t; sb = a[3] + (z[3] - a[3]) * t
      srad = a[4] + (z[4] - a[4]) * t
      settings.invalidateOutline()
      if (opening) {
        badge.alpha = if (t < 0.55f) 1f else (1f - (t - 0.55f) / 0.45f).coerceIn(0f, 1f)
        content?.alpha = if (t < 0.55f) 0f else ((t - 0.55f) / 0.45f).coerceIn(0f, 1f)
      } else {
        content?.alpha = (1f - t * 2f).coerceIn(0f, 1f)
      }
    }
    addListener(object : android.animation.AnimatorListenerAdapter() {
      override fun onAnimationEnd(an: android.animation.Animator) {
        badge.visibility = View.GONE
        if (opening) { settings.clipToOutline = false; content?.alpha = 1f }
        else if (!settingsOpen) settings.visibility = View.GONE
      }
    })
    start()
  }
}
''')

# ---------- More animations ----------
rep('private fun pick(u: Uri) {', '''private fun pick(u: Uri) {
  pickInner(u)
  card.scaleX = 0.9f; card.scaleY = 0.9f
  card.animate().scaleX(1f).scaleY(1f).setDuration(450).setInterpolator(android.view.animation.OvershootInterpolator(3f)).start()
}

private var bob: android.animation.ObjectAnimator? = null

private fun pickInner(u: Uri) {''')
rep('card.minimumHeight = dp(220)', '''card.minimumHeight = dp(220)
bob?.cancel(); label.translationY = 0f
if (hint) bob = android.animation.ObjectAnimator.ofFloat(label, View.TRANSLATION_Y, 0f, -dp(14).toFloat()).apply {
  duration = 700; repeatMode = android.animation.ValueAnimator.REVERSE; repeatCount = android.animation.ValueAnimator.INFINITE
  interpolator = android.view.animation.AccelerateDecelerateInterpolator(); start()
}''')
rep('confirm.visibility = if (t.isNullOrBlank()) View.GONE else View.VISIBLE', '''val want = if (t.isNullOrBlank()) View.GONE else View.VISIBLE
                  if (confirm.visibility != want) {
                    confirm.visibility = want
                    if (want == View.VISIBLE) {
                      confirm.alpha = 0f; confirm.translationY = dp(16).toFloat()
                      confirm.animate().alpha(1f).translationY(0f).setDuration(300).setInterpolator(android.view.animation.DecelerateInterpolator(2f)).start()
                    }
                  }''')
rep('if (click != null) r.setOnClickListener { click() }', 'if (click != null) { r.setOnClickListener { click() }; pressy(r) }')
rep('if (ev.action == MotionEvent.ACTION_UP) { if (startY - ev.rawY > dp(50)) swipeSend() else v.performClick() }', '''if (ev.action == MotionEvent.ACTION_MOVE) {
                  val d = (startY - ev.rawY).coerceIn(0f, dp(200).toFloat())
                  card.translationY = -d * 0.45f; card.scaleX = 1f - d / dp(2400); card.scaleY = 1f + d / dp(1800)
                }
                if (ev.action == MotionEvent.ACTION_UP || ev.action == MotionEvent.ACTION_CANCEL) {
                  val up = startY - ev.rawY
                  val go = ev.action == MotionEvent.ACTION_UP && up > dp(50)
                  if (go) swipeSend()
                  if (!go || !sending) {
                    if (ev.action == MotionEvent.ACTION_UP && up < dp(8)) v.performClick()
                    card.animate().translationY(0f).scaleX(1f).scaleY(1f).setDuration(420).setInterpolator(android.view.animation.OvershootInterpolator(2.5f)).start()
                  }
                }''')
rep('root.post { entrance() }', '''root.post { entrance() }
root.post {
  root.findViewWithTag<View>("bar")?.let { it.translationY = dp(90).toFloat(); it.animate().translationY(0f).setStartDelay(250).setDuration(520).setInterpolator(android.view.animation.DecelerateInterpolator(2f)).start() }
  root.findViewWithTag<View>("fab")?.let { it.scaleX = 0f; it.scaleY = 0f; it.animate().scaleX(1f).scaleY(1f).setStartDelay(550).setDuration(500).setInterpolator(android.view.animation.OvershootInterpolator(3f)).start() }
}''')

if bal(s) != 0:
    raise SystemExit(f"BRACE MISMATCH in {p}: {{={s.count('{')} vs }}={s.count('}')}")

open(p, 'w', encoding='utf-8', errors='surrogatepass').write(s)
print('animation patch applied')
