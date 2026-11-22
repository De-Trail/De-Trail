# Renderuje diagrams/**/*.puml (źródła, także w podkatalogach, np. diagrams/chapter7/)
# do out/diagrams/**/*.{svg,pdf} (pliki generowane, ta sama struktura katalogów).
# PlantUML robi SVG, rsvg-convert zamienia go na wektorowy PDF dla LaTeX-a.
# W dokumencie: \pumlfigure{chapter7/nazwa}{opis}  (ścieżka względem diagrams/, bez rozszerzenia).
use File::Find;
use File::Path qw(make_path);
use File::Basename qw(dirname);
use Cwd qw(getcwd);

my $src_root = 'diagrams';
my $gen_root = 'out/diagrams';
my $cwd      = getcwd();

if (-d $src_root) {
    my @sources;
    find({ wanted => sub { push @sources, $File::Find::name if /\.puml\z/ }, no_chdir => 1 }, $src_root);
    foreach my $src (sort @sources) {
        (my $rel = $src) =~ s{^\Q$src_root\E/}{};   # np. chapter7/example1.puml
        $rel =~ s{\.puml\z}{};                       # np. chapter7/example1
        my $outdir = "$cwd/$gen_root/" . dirname($rel);
        my $svg    = "$outdir/" . ($rel =~ s{^.*/}{}r) . ".svg";
        my $pdf    = "$cwd/$gen_root/$rel.pdf";
        next if -e $pdf && -M $pdf < -M $src;        # aktualny
        make_path($outdir);
        # plantuml: -o to katalog wyjściowy (tu bezwzględny)
        system('plantuml', '-tsvg', '-o', $outdir, $src) == 0
            && system('rsvg-convert', '-f', 'pdf', '-o', $pdf, $svg) == 0
            or warn "Nie udało się wyrenderować $src\n";
    }
}
