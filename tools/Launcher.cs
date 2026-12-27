// Small .NET Framework launcher for the Windows x64 zip. No shell or elevation.
using System;
using System.IO;
using System.Text;
using System.Linq;
using System.Threading;
using System.Diagnostics;
using System.Windows.Forms;
using System.Drawing;
using System.Security.Cryptography;

static class Launcher {
    static readonly string Root = AppDomain.CurrentDomain.BaseDirectory;
    static readonly string Local = Path.Combine(Root, ".runtime");
    static readonly string Python = Path.Combine(Local, "env", "Scripts", "python.exe");
    static readonly string Uv = Path.Combine(Root, "tools", "uv.exe");

    // Pass user arguments as literal Windows arguments, including spaces and trailing slashes.
    static string Quote(string value) {
        var result = new StringBuilder("\"");
        int n = 0;
        foreach (char c in value) {
            if (c == '\\') { n++; continue; }
            result.Append('\\', c == '"' ? n*2+1 : n).Append(c);
            n = 0;
        }
        return result.Append('\\', n*2).Append('"').ToString();
    }

    static int Run(string exe, params string[] args) {
        var start = new ProcessStartInfo(exe, String.Join(" ", args.Select(Quote))) {
            UseShellExecute=false, CreateNoWindow=true, WorkingDirectory=Root
        };
        using (var child=Process.Start(start)) {
            child.WaitForExit();
            return child.ExitCode;
        }
    }

    static void Setup() {
        Directory.CreateDirectory(Local);
        var marker=Path.Combine(Local,"ready");
        string digest;
        using (var sha=SHA256.Create()) {
            digest=BitConverter.ToString(sha.ComputeHash(File.ReadAllBytes("requirements-studio.txt")));
        }
        if (File.Exists(Python) && File.Exists(marker) && File.ReadAllText(marker)==digest) return;
        Environment.SetEnvironmentVariable("UV_NO_CONFIG","1");
        Environment.SetEnvironmentVariable("UV_SYSTEM_CERTS","true");
        Environment.SetEnvironmentVariable("UV_PYTHON_INSTALL_DIR",Path.Combine(Local,"python"));
        Environment.SetEnvironmentVariable("UV_PYTHON_INSTALL_REGISTRY","0");
        Environment.SetEnvironmentVariable("UV_PYTHON_INSTALL_BIN","0");
        Environment.SetEnvironmentVariable("UV_CACHE_DIR",Path.Combine(Local,"cache"));
        Environment.SetEnvironmentVariable("UV_LINK_MODE","copy");
        if (!File.Exists(Python) &&
            Run(Uv,"venv","--managed-python","--no-project","--python","3.13.18",Path.Combine(Local,"env"))!=0)
            throw new Exception("Could not prepare the private Python runtime. Check Internet access, free space and folder permissions.");
        if (Run(Uv,"pip","install","--require-hashes","--only-binary",":all:","--python",Python,"-r","requirements-studio.txt")!=0 ||
            Run(Uv,"pip","check","--python",Python)!=0)
            throw new Exception("Could not install the pinned Studio packages. Check access to PyPI and retry.");
        File.WriteAllText(marker,digest);
    }

    [STAThread]
    static int Main(string[] args) {
        bool quiet=args.Contains("--snapshot");
        Directory.SetCurrentDirectory(Root);
        Application.EnableVisualStyles();
        try {
            if (!File.Exists("run_studio.py") || !File.Exists(@".work\ui-build\tiivoo_ui.dll") || !File.Exists(Uv))
                throw new Exception("Extract the complete ZIP to a writable folder and keep the files together.");
            using (var mutex=new Mutex(false,@"Local\TiivooStudioSetup")) {
                bool held;
                try { held=mutex.WaitOne(0); } catch (AbandonedMutexException) { held=true; }
                if (!held) throw new Exception("Another copy is preparing Studio. Wait for it to finish.");
                try {
                    if (quiet || File.Exists(Path.Combine(Local,"ready"))) Setup();
                    else FirstRun();
                } finally { mutex.ReleaseMutex(); }
            }
            var launch=new [] {"-E","-s","-B","run_studio.py"}.Concat(args).ToArray();
            int status=Run(Python,launch);
            if (status!=0 && !quiet)
                MessageBox.Show("Studio stopped. Check the command options or run .runtime\\env\\Scripts\\python.exe run_studio.py from the extracted folder for details.","Tiivoo Studio");
            return status;
        } catch (Exception e) {
            if (!quiet) MessageBox.Show(e.Message,"Tiivoo Studio",MessageBoxButtons.OK,MessageBoxIcon.Warning);
            return 1;
        }
    }

    static void FirstRun() {
        using (var window=new Form()) {
            window.Text="Tiivoo Studio";
            window.Icon=Icon.ExtractAssociatedIcon(Application.ExecutablePath);
            window.AutoScaleMode=AutoScaleMode.Dpi;
            window.ClientSize=new Size(465,156);
            window.ControlBox=false;
            window.FormBorderStyle=FormBorderStyle.FixedDialog;
            window.StartPosition=FormStartPosition.CenterScreen;
            window.BackColor=Color.FromArgb(16,31,38);
            window.Controls.Add(new Label {Text="Preparing Tiivoo Studio", AutoSize=true, Location=new Point(20,17), ForeColor=Color.FromArgb(101,231,189),Font=new Font("Segoe UI",15,FontStyle.Bold)});
            window.Controls.Add(new Label {Text="Downloading Python and the display tools to this folder.\r\nThis first launch needs an Internet connection.", AutoSize=true,Location=new Point(22,60),ForeColor=Color.White, Font=new Font("Segoe UI",10)});
            window.Controls.Add(new ProgressBar {Style=ProgressBarStyle.Marquee, Location=new Point(24,118), Size=new Size(417,9)});
            Exception error=null;
            window.Shown+=delegate {
                var background=new Thread(delegate() {
                    try { Setup(); } catch (Exception e) { error=e; }
                    window.BeginInvoke(new Action(window.Close));
                });
                background.Start();
            };
            Application.Run(window);
            if (error!=null) throw error;
        }
    }
}
