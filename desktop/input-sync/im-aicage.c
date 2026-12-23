// GTK3/X11: resolve transient Unicode mappings without trusting the client cache.
#include <gtk/gtk.h>
#include <gtk/gtkimmodule.h>
#include <gdk/gdkx.h>

typedef struct { GtkIMContextSimple parent; guint16 code; gunichar held; } SyncIM;
typedef GtkIMContextSimpleClass SyncIMClass;
G_DEFINE_DYNAMIC_TYPE(SyncIM, sync_im, GTK_TYPE_IM_CONTEXT_SIMPLE)

static gunichar transient_char(GdkEventKey *e) {
    if (!e->window || !GDK_IS_X11_WINDOW(e->window) || e->hardware_keycode < 8 ||
        e->hardware_keycode > 255) return 0;
    int n = 0;
    KeySym *map = XGetKeyboardMapping(GDK_WINDOW_XDISPLAY(e->window), e->hardware_keycode, 1, &n);
    if (!map) return 0;
    KeySym k = NoSymbol;
    for (int i = 0; i < n; ++i) {
        if (!map[i]) continue;
        if (k && map[i] != k) { k = NoSymbol; break; }
        k = map[i];
    }
    XFree(map);
    if ((k >> 24) != 1) return 0;
    gunichar c = k & 0xffffff;
    return c >= 0x100 && g_unichar_validate(c) && g_unichar_isprint(c) ? c : 0;
}
static void flush_char(SyncIM *s) {
    char buf[8] = {0};
    g_unichar_to_utf8(s->held, buf);
    s->held = 0;
    g_signal_emit_by_name(s, "commit", buf);
}
static gboolean filter(GtkIMContext *ctx, GdkEventKey *e) {
    SyncIM *s = (SyncIM *)ctx;
    if (e->type == GDK_KEY_RELEASE && s->held && e->hardware_keycode == s->code) {
        flush_char(s);
        return TRUE;
    }
    if (e->type == GDK_KEY_PRESS) {
        if (s->held) flush_char(s);
        if (!(e->state & (GDK_CONTROL_MASK|GDK_MOD1_MASK|GDK_SUPER_MASK|GDK_META_MASK))) {
            s->held = transient_char(e);
            s->code = e->hardware_keycode;
            if (s->held) return TRUE;
        }
    }
    return GTK_IM_CONTEXT_CLASS(sync_im_parent_class)->filter_keypress(ctx,e);
}
static void reset(GtkIMContext *ctx) {
    ((SyncIM *)ctx)->held = 0;
    GTK_IM_CONTEXT_CLASS(sync_im_parent_class)->reset(ctx);
}
static void sync_im_init(SyncIM *s) {}
static void sync_im_class_finalize(SyncIMClass *c) {}
static void sync_im_class_init(SyncIMClass *c) {
    GTK_IM_CONTEXT_CLASS(c)->filter_keypress = filter;
    GTK_IM_CONTEXT_CLASS(c)->reset = reset;
}
G_MODULE_EXPORT void im_module_init(GTypeModule *m) { sync_im_register_type(m); }
G_MODULE_EXPORT void im_module_exit(void) {}
G_MODULE_EXPORT void im_module_list(const GtkIMContextInfo ***out, int *count) {
    static const GtkIMContextInfo info = {"aicage","AICage Unicode","","",""};
    static const GtkIMContextInfo *list[] = {&info};
    *out = list; *count = 1;
}
G_MODULE_EXPORT GtkIMContext *im_module_create(const gchar *id) {
    return g_str_equal(id,"aicage") ? g_object_new(sync_im_get_type(), NULL) : NULL;
}
