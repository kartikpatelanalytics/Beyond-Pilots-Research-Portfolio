# Step 17: base R analysis. No packages beyond base R required.
# Descriptive matched comparisons only; seeds share one synthetic dataset.
args <- commandArgs(trailingOnly=TRUE)
if (length(args) != 1L) stop("Usage: Rscript analyse_results.R OUTPUT_DIRECTORY")
out <- args[1]
s <- read.csv(file.path(out, "run_summary.csv"), stringsAsFactors=FALSE)
d <- read.csv(file.path(out, "daily_network.csv"), stringsAsFactors=FALSE)
core <- subset(s, experiment=="core")
stopifnot(!anyDuplicated(core[c("scenario","seed","rollout")]))
metrics <- c("final_active","active_store_days","failure_cost","total_cost",
             "fulfillment_rate","network_decision_error_rate","shortage",
             "discarded","recovered","operation_unserved")
means <- aggregate(core[metrics], core[c("scenario","rollout")], mean)
write.csv(means, file.path(out,"r_core_means.csv"), row.names=FALSE)
reference <- subset(core, rollout=="direct", select=c("scenario","seed",metrics))
names(reference)[-(1:2)] <- paste0(metrics,"_direct")
alt <- subset(core, rollout %in% c("fixed","adaptive","none"))
paired <- merge(alt, reference, by=c("scenario","seed"))
stopifnot(nrow(paired)==nrow(alt))
for (metric in metrics) paired[[paste0(metric,"_difference")]] <-
  paired[[metric]] - paired[[paste0(metric,"_direct")]]
diffs <- paste0(metrics,"_difference")
write.csv(paired[c("scenario","seed","rollout",diffs)],
          file.path(out,"r_paired_seed_differences.csv"), row.names=FALSE)
funs <- list(mean=mean, minimum=min, maximum=max)
for (fn in names(funs)) {
  x <- aggregate(paired[diffs], paired[c("scenario","rollout")], funs[[fn]])
  write.csv(x, file.path(out,paste0("r_paired_",fn,".csv")), row.names=FALSE)
}
f <- subset(s, experiment=="factorial")
fm <- c("active_decision_error_rate","local_miss_rate","failure_cost","total_cost","operation_unserved")
write.csv(aggregate(f[fm],f[c("scenario","governance","technology")],mean),
          file.path(out,"r_factorial_means.csv"),row.names=FALSE)
png(file.path(out,"r_rollout_trajectories.png"), width=1200,height=750,res=130)
b <- subset(d,experiment=="core" & scenario=="baseline")
z <- aggregate(active~day+rollout,b,mean)
cols <- c(none="#737373",direct="#D97706",fixed="#2563EB",adaptive="#047857")
plot(NA,xlim=range(z$day),ylim=c(0,500),xlab="Calendar day",ylab="Active stores",
     main="Synthetic rollout trajectories: baseline")
for (p in names(cols)) {
  a <- z[z$rollout==p,]; a <- a[order(a$day),]
  lines(a$day,a$active,type="s",col=cols[p],lwd=2)
}
legend("topleft",legend=names(cols),col=cols,lwd=2,bty="n")
dev.off()
png(file.path(out,"r_failure_cost_comparison.png"),width=1400,height=800,res=140)
m <- xtabs(failure_cost~rollout+scenario, means)
m <- m[names(cols),,drop=FALSE]
par(mar=c(9,6,3,1))
barplot(m/1e6,beside=TRUE,col=cols,las=2,ylab="Failure cost (million synthetic units)",
        main="Matched synthetic network experiments")
legend("topright",legend=names(cols),fill=cols,bty="n",cex=.85)
dev.off()
writeLines(c("R ANALYSIS COMPLETE","Descriptive comparisons across paired seeds only.",
             "No p-values: seeds are conditional on a single synthetic input dataset.",
             "Rollout arms have unequal AI exposure; lower costs do not imply superior performance at equal adoption."),
           file.path(out,"r_analysis_note.txt"))
cat("R ANALYSIS COMPLETE\n")
