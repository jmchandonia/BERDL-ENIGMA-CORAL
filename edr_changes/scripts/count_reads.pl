#!/usr/bin/perl
# Count reads and bases in every reads file listed in this area's manifest.tsv.
# Same output as genome_processing/scripts/count_reads.pl: <reads file>_reads_count.txt beside the reads,
# holding "read_count" and "total_bases" lines. A count is (re)made when missing or older than the reads file.
# The area (enrichments, shotgun_metagenomics, ...) is the directory above this script, so the script
# works unchanged on niya and on dipa. Each file of a pair is counted separately.
# usage: count_reads.pl [--dry-run]
use strict;
use warnings;
use File::Basename;
use Cwd 'abs_path';

my $dry = (@ARGV && $ARGV[0] eq '--dry-run');
my $root = dirname(dirname(abs_path($0)));
open(my $in, '<', "$root/manifest.tsv") or die "no manifest in $root\n";
<$in>;
my ($todo, $done, $missing) = (0, 0, 0);
while (<$in>) {
    chomp;
    my (undef, undef, $dt, $reads) = split(/\t/);
    next if (!defined($dt) || $dt !~ /Reads/ || !defined($reads));
    next if ($reads !~ /\.(fastq|fq)(\.gz)?$/);
    my $readsFile = "$root/$reads";
    if (! -e $readsFile) { $missing++; next; }
    (my $readsCount = $readsFile) =~ s/\.(fastq|fq)(\.gz)?$/_reads_count.txt/;
    if ((! -e $readsCount) || (-M $readsCount > -M $readsFile)) {
        $todo++;
        next if $dry;
        print "counting reads in $reads\n";
        my $cat = ($readsFile =~ /\.gz$/) ? "gzip -dc" : "cat";
        my $tmp = "$readsCount.tmp$$";
        system("$cat '$readsFile' | awk 'NR%4==2 {bases+=length(\$0)} END {print \"read_count\\t\"NR/4\"\\ntotal_bases\\t\"bases}' > '$tmp'") == 0
            or do { unlink $tmp; warn "failed: $reads\n"; next; };
        rename($tmp, $readsCount);
    } else {
        $done++;
    }
}
close($in);
print "$root: $todo to count, $done up to date, $missing listed but not on disk\n";
