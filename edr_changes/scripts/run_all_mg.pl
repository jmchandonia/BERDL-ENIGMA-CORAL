#!/usr/bin/perl
# Hourly driver for the shotgun_metagenomics area of the ENIGMA Data Repository: runs each of the area's
# scripts in order; every script does only what is missing. Counterpart of genome_processing/scripts/run_all.sh.
# Runs from cron on niya:
#   30 * * * * (/bin/pgrep run_all_mg.pl || <area>/scripts/run_all_mg.pl)
# Output is appended to <area>/scripts/run_all_mg.log. Add new steps to @steps.
use strict;
use warnings;
use File::Basename;
use Cwd 'abs_path';
use POSIX 'strftime';

my $dir = dirname(abs_path($0));
my @steps = (
    "count_reads.pl",      # read and base counts beside every reads file in the manifest
    "run_bin_quality_mg.py",   # CheckM2 and GTDB-Tk per bin set; quality tables; MAG summaries
);

open(my $log, '>>', "$dir/run_all_mg.log") or die "cannot write $dir/run_all_mg.log\n";
select((select($log), $| = 1)[0]);
for my $step (@steps) {
    print $log strftime("%Y-%m-%d %H:%M:%S", localtime), " running $step\n";
    my $out = `$dir/$step 2>&1`;
    print $log $out;
    print $log strftime("%Y-%m-%d %H:%M:%S", localtime), " $step exited with status ", ($? >> 8), "\n" if $?;
}
close($log);
