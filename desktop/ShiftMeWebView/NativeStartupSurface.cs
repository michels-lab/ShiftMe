using System.Drawing.Drawing2D;
using System.Drawing.Text;

namespace ShiftMeWebView;

// Native startup surface, visible even before the WebView process exists.
// Uses the same approved assets and geometry as StartupSurface in Michel's Life.
internal sealed class NativeStartupSurface : Control
{
    private readonly Bitmap product;
    private readonly Bitmap studio;
    internal int PaintCount { get; private set; }

    internal NativeStartupSurface()
    {
        var assets = Path.Combine(AppContext.BaseDirectory, "frontend", "branding");
        product = LoadCopy(Path.Combine(assets, "horizon.png"));
        try { studio = LoadCopy(Path.Combine(assets, "michels-lab-mark.png")); }
        catch { product.Dispose(); throw; }
        SetStyle(ControlStyles.UserPaint | ControlStyles.AllPaintingInWmPaint |
            ControlStyles.OptimizedDoubleBuffer | ControlStyles.ResizeRedraw, true);
        Dock = DockStyle.Fill;
        BackColor = Color.FromArgb(5, 8, 22);
        AccessibleName = "ShiftMe — Michel's Lab";
        AccessibleDescription = "Verificando perfil y biblioteca";
        TabStop = false;
    }

    private static Bitmap LoadCopy(string path)
    {
        using var image = new Bitmap(path);
        return new Bitmap(image);
    }

    protected override void OnPaint(PaintEventArgs e)
    {
        base.OnPaint(e);
        if (Width <= 0 || Height <= 0) return;
        var g = e.Graphics;
        using var background = new LinearGradientBrush(ClientRectangle,
            Color.FromArgb(32, 18, 58), BackColor, LinearGradientMode.Vertical);
        g.FillRectangle(background, ClientRectangle);
        double unit = Math.Min(Math.Min(DeviceDpi / 96.0, Width / 400.0),
            Math.Min(Height / 240.0, Math.Min(product.Width, product.Height) / 160.0));
        if (unit <= 0) return;
        float side = (float)(160 * unit), center = Width / 2f;
        float top = (float)((Height - 224 * unit) / 2);
        g.InterpolationMode = InterpolationMode.HighQualityBicubic;
        g.PixelOffsetMode = PixelOffsetMode.HighQuality;
        g.DrawImage(product, new RectangleF(center - (float)(96 * unit) - side / 2, top, side, side));
        g.DrawImage(studio, new RectangleF(center + (float)(96 * unit) - side / 2, top, side, side));
        g.TextRenderingHint = TextRenderingHint.AntiAliasGridFit;
        using var title = new Font("Segoe UI", (float)(24 * unit), FontStyle.Bold, GraphicsUnit.Pixel);
        using var credit = new Font("Segoe UI", (float)(13 * unit), FontStyle.Regular, GraphicsUnit.Pixel);
        using var white = new SolidBrush(Color.FromArgb(239, 245, 255));
        using var muted = new SolidBrush(Color.FromArgb(192, 204, 227));
        using var align = new StringFormat { Alignment = StringAlignment.Center, LineAlignment = StringAlignment.Center };
        g.DrawString("ShiftMe", title, white, new PointF(center, top + (float)(186.5 * unit)), align);
        g.DrawString("Michel’s Lab · Verificando perfil", credit, muted, new PointF(center, top + (float)(213 * unit)), align);
        PaintCount++;
    }

    protected override void Dispose(bool disposing)
    {
        if (disposing) { product.Dispose(); studio.Dispose(); }
        base.Dispose(disposing);
    }
}
