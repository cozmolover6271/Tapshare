import re
p = 'app/src/main/java/com/tapdrop/MainActivity.kt'
s = open(p, encoding='utf-8').read()

def rep(old, new):
    global s
    if s.count(old) != 1:
        raise SystemExit('PATCH FAILED at: ' + old[:90])
    s = s.replace(old, new)

def rx(pattern, new):
    global s
    s, n = re.subn(pattern, lambda m: new, s, count=1)
    if n != 1:
        raise SystemExit('PATCH FAILED at: ' + pattern[:90])

# ---------- Smoke burst view ----------
rep('class MainActivity : Activity() {', '''class Smoke(c: Context) : View(c) {
  private class P(val angle: Float, val dist: Float, val size: Float, val delay: Float, val shader: RadialGradient)
  private var ps: List<P> = emptyList()
  private var start = 0L
  private val paint = Paint(Paint.ANTI_ALIAS_FLAG)
  fun burst(colors: IntArray) {
    val r = java.util.Random()
    ps = List(48) {
      val col = colors[it % colors.size]
      P(90f + r.nextFloat() * 90f, 0.35f + r.nextFloat() * 0.75f, 0.5f + r.nextFloat() * 0.7f, r.nextFloat() * 0.25f,
        RadialGradient(0f, 0f, 1f, intArrayOf(col, Color.argb(120, Color.red(col), Color.green(col), Color.blue(col)), Color.TRANSPARENT),
          floatArrayOf(0f, 0.55f, 1f), Shader.TileMode.CLAMP))
    }
    start = SystemClock.uptimeMillis(); invalidate()
  }
  override fun onDraw(cv: Canvas) {
    if (ps.isEmpty()) return
    val t = (SystemClock.uptimeMillis() - start) / 1500f
    if (t >= 1f) { ps = emptyList(); return }
    val w = width.toFloat(); val h = height.toFloat()
    val reach = Math.hypot(w.toDouble(), h.toDouble()).toFloat()
    for (q in ps) {
      val k = ((t - q.delay) / (1f - q.delay)).coerceIn(0f, 1f)
      if (k <= 0f) continue
      val e = 1f - (1f - k) * (1f - k)
      val rad = reach * q.size * 0.28f * (0.3f + e)
      val a = Math.toRadians(q.angle.toDouble())
      val x = w + Math.cos(a).toFloat() * reach * q.dist * e
      val y = Math.sin(a).toFloat() * reach * q.dist * e
      paint.shader = q.shader
      paint.alpha = (255f * Math.sin(Math.PI * k).toFloat() * 0.55f).toInt()
      cv.save(); cv.translate(x, y); cv.scale(rad, rad); cv.drawCircle(0f, 0f, 1f, paint); cv.restore()
    }
    postInvalidateOnAnimation()
  }
}

class MainActivity : Activity() {''')
rep('root.addView(settings, FrameLayout.LayoutParams(-1, -1))', '''root.addView(settings, FrameLayout.LayoutParams(-1, -1))
smoke = Smoke(this); smoke.elevation = dp(30).toFloat()
root.addView(smoke, FrameLayout.LayoutParams(-1, -1))''')

# ---------- Colours and theme fade smoothly, with the smoke burst ----------
rx(r'private fun applyTheme\(\) \{\s*pal = computePal\(\)', '''private var themeReady = false
private lateinit var smoke: Smoke
private var themeAnim: android.animation.ValueAnimator? = null

private fun blend(a: Pal, b: Pal, t: Float): Pal {
  fun m(x: Int, y: Int) = Tones.mix(x, y, t)
  return Pal(b.dark, m(a.bg, b.bg), m(a.sc, b.sc), m(a.sch, b.sch), m(a.schh, b.schh), m(a.on, b.on), m(a.onv, b.onv),
    m(a.pri, b.pri), m(a.onPri, b.onPri), m(a.priC, b.priC), m(a.onPriC, b.onPriC), m(a.secC, b.secC), m(a.onSecC, b.onSecC), m(a.line, b.line))
}

private fun applyTheme() {
  val to = computePal()
  if (!themeReady) { themeReady = true; pal = to; applyFrame(); showPeers(); return }
  themeAnim?.cancel()
  val from = pal
  smoke.burst(intArrayOf(to.pri, to.priC, to.secC, Tones.mix(to.pri, Color.WHITE, 0.4f)))
  themeAnim = android.animation.ValueAnimator.ofFloat(0f, 1f).apply {
    duration = 900
    interpolator = android.view.animation.DecelerateInterpolator(1.5f)
    addUpdateListener { pal = blend(from, to, it.animatedValue as Float); applyFrame() }
    addListener(object : android.animation.AnimatorListenerAdapter() {
      var cancelled = false
      override fun onAnimationCancel(a: android.animation.Animator) { cancelled = true }
      override fun onAnimationEnd(a: android.animation.Animator) {
        if (cancelled) return
        pal = to; applyFrame(); showPeers(); if (settingsOpen) renderSettings()
      }
    })
    start()
  }
}

private fun applyFrame() {''')
rx(r'walk\(root\)\s*showPeers\(\)', 'walk(root)')
rep('segmented(listOf("System", "Light", "Dark"), mode) { prefs.edit().putInt("mode", it).apply(); applyTheme(); renderSettings() },',
    'segmented(listOf("System", "Light", "Dark"), mode) { prefs.edit().putInt("mode", it).apply(); applyTheme() },')
rep('setOnClickListener { prefs.edit().putInt("accent", a).apply(); applyTheme(); renderSettings() }', '''setOnClickListener { v ->
                    prefs.edit().putInt("accent", a).apply(); applyTheme()
                    v.animate().scaleX(1.3f).scaleY(1.3f).setDuration(140).withEndAction {
                      v.animate().scaleX(1f).scaleY(1f).setDuration(320).setInterpolator(android.view.animation.OvershootInterpolator(3f)).start()
                    }.start()
                  }''')

# ---------- Theme pills slide their colour across ----------
rep('val last = opts.size - 1', '''val last = opts.size - 1
              val segs = ArrayList<TextView>()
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
                segs[sel].animate().scaleX(1.08f).scaleY(1.08f).setDuration(120).withEndAction {
                  segs[sel].animate().scaleX(1f).scaleY(1f).setDuration(300).setInterpolator(android.view.animation.OvershootInterpolator(3f)).start()
                }.start()
              }''')
rep('setOnClickListener { pick(i) }', 'setOnClickListener { pill(i); pick(i) }')
rep('g.addView(t, LinearLayout.LayoutParams(0, dp(44), 1f).apply { if (i > 0) leftMargin = dp(2) })',
    'segs.add(t); g.addView(t, LinearLayout.LayoutParams(0, dp(44), 1f).apply { if (i > 0) leftMargin = dp(2) })')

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
rx(r'private fun openSettings\(\) \{\s*renderSettings\(\)', '''private fun staggerSettings() {
  for (i in 0 until settingsList.childCount) {
    val c = settingsList.getChildAt(i)
    c.alpha = 0f; c.translationY = dp(36).toFloat()
    c.animate().alpha(1f).translationY(0f).setStartDelay(60L * i + 80).setDuration(420)
      .setInterpolator(android.view.animation.DecelerateInterpolator(2f)).start()
  }
}

private fun entrance() {
  val box = (root.getChildAt(1) as ScrollView).getChildAt(0) as LinearLayout
  for (i in 0 until box.childCount) {
    val c = box.getChildAt(i)
    c.alpha = 0f; c.translationY = dp(30).toFloat()
    c.animate().alpha(1f).translationY(0f).setStartDelay(70L * i).setDuration(450)
      .setInterpolator(android.view.animation.DecelerateInterpolator(2f)).start()
  }
}

private val popped = HashSet<String>()

private fun openSettings() {
  renderSettings(); staggerSettings()''')
rep('setContentView(root)', 'setContentView(root)\nroot.post { entrance() }')
rep('item.setOnLongClickListener { phoneMenu(ep, item); true }', '''item.setOnLongClickListener { phoneMenu(ep, item); true }
              if (popped.add(ep)) {
                item.scaleX = 0f; item.scaleY = 0f
                item.animate().scaleX(1f).scaleY(1f).setDuration(450).setInterpolator(android.view.animation.OvershootInterpolator(2.5f)).start()
              }''')
rep('air.clear(); names.clear();', 'air.clear(); names.clear(); popped.clear();')

open(p, 'w', encoding='utf-8').write(s)
print('animation patch applied')
