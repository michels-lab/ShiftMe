namespace ShiftMeWebView;

// The browser never supplies a filename. Each selected path is explicitly
// assigned once by the owner in a native dialog; no filename sort guesses.
internal static class NativeBatchAssignment
{
    private static readonly string[] Phases = { "midnight", "dawn", "day", "noon", "dusk", "night" };
    private static readonly string[] Labels = { "Madrugada", "Amanecer", "Mañana", "Mediodía", "Tarde", "Noche" };

    internal static Dictionary<string, string>? Choose(IWin32Window owner)
    {
        using var picker = new OpenFileDialog {
            Title = "Seleccionar seis imágenes distintas",
            Filter = "Imágenes (*.jpg;*.jpeg;*.png;*.bmp)|*.jpg;*.jpeg;*.png;*.bmp",
            CheckFileExists = true, Multiselect = true, RestoreDirectory = true
        };
        if (picker.ShowDialog(owner) != DialogResult.OK) return null;
        var paths = picker.FileNames;
        if (paths.Length != 6 || paths.Distinct(StringComparer.OrdinalIgnoreCase).Count() != 6)
        {
            MessageBox.Show(owner, "Selecciona exactamente seis imágenes distintas.", "ShiftMe", MessageBoxButtons.OK, MessageBoxIcon.Information);
            return null;
        }
        using var dialog = new Form {
            Text = "Asignar fases", StartPosition = FormStartPosition.CenterParent,
            ClientSize = new Size(640, 320), MinimumSize = new Size(500, 350),
            ShowInTaskbar = false, AutoScaleMode = AutoScaleMode.Dpi
        };
        var grid = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 2, RowCount = 8, Padding = new Padding(16) };
        grid.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute, 112));
        grid.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
        for (int i=0;i<8;i++) grid.RowStyles.Add(new RowStyle(SizeType.Percent, 12.5f));
        var instructions = new Label { Text="Elige qué archivo corresponde a cada fase. Cada archivo debe usarse una sola vez.", Dock=DockStyle.Fill, AutoSize=true };
        grid.Controls.Add(instructions,0,0);grid.SetColumnSpan(instructions,2);
        var choices = new ComboBox[6];
        var confirm = new Button { Text="Asignar imágenes", Enabled=false, AutoSize=true, DialogResult=DialogResult.OK };
        for (int i=0;i<6;i++)
        {
            grid.Controls.Add(new Label { Text=Labels[i], Dock=DockStyle.Fill, TextAlign=ContentAlignment.MiddleLeft },0,i+1);
            var choice = choices[i] = new ComboBox { DropDownStyle=ComboBoxStyle.DropDownList, Dock=DockStyle.Fill };
            choice.Items.AddRange(paths.Select((path,index)=>(object)$"{index+1}. {Path.GetFileName(path)} — {Path.GetDirectoryName(path)}").ToArray());
            choice.SelectedIndexChanged += (_,_) => confirm.Enabled = choices.All(c=>c is not null && c.SelectedIndex>=0) && choices.Select(c=>c.SelectedIndex).Distinct().Count()==6;
            grid.Controls.Add(choice,1,i+1);
        }
        var actions = new FlowLayoutPanel { Dock=DockStyle.Fill, FlowDirection=FlowDirection.RightToLeft };
        var cancel = new Button { Text="Cancelar", AutoSize=true, DialogResult=DialogResult.Cancel };
        actions.Controls.Add(confirm);actions.Controls.Add(cancel);
        grid.Controls.Add(actions,0,7);grid.SetColumnSpan(actions,2);
        dialog.Controls.Add(grid);dialog.AcceptButton=confirm;dialog.CancelButton=cancel;
        if (dialog.ShowDialog(owner)!=DialogResult.OK || !confirm.Enabled) return null;
        return Phases.Select((phase,i)=>(phase,path:paths[choices[i].SelectedIndex])).ToDictionary(x=>x.phase,x=>x.path);
    }
}
