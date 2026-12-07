# Optional base R independent cross-check of Steps 3–12 numerical outputs.
# Usage: Rscript verify_core_in_R.R /path/to/final_simulation.zip /path/to/analysis_folder
# Written but not executed in this environment (R unavailable).
args <- commandArgs(trailingOnly=TRUE)
stopifnot(length(args)==2)
archive <- args[1]; out <- file.path(args[2],"outputs")
entries <- unzip(archive,list=TRUE)$Name
read_member <- function(filename) {
  x <- entries[!grepl("^__MACOSX/",entries) & basename(entries)==filename]
  stopifnot(length(x)==1)
  con <- unz(archive,x)  # read.csv opens and closes the connection itself
  read.csv(con,stringsAsFactors=FALSE)
}
r <- read_member("run_summary.csv"); d <- read_member("daily_network.csv")
stopifnot(nrow(r)==108,nrow(d)==28188)
core <- subset(r,experiment=="core")
fac <- subset(r,experiment=="factorial")
stopifnot(nrow(core)==72,nrow(fac)==24)
metric <- function(x,m) {
  switch(m,
   failure_cost=sum(x$failure_cost),
   total_cost=sum(x$total_cost),
   network_error_pp=100*sum(x$executed_wrong)/(500*nrow(x)),
   active_error_pp=100*sum(x$active_executed_wrong)/sum(x$active),
   fulfilment_pp=100*sum(x$served)/sum(x$demand),
   active_store_days=sum(x$active),
   local_miss_pp=100*sum(x$missed_local)/sum(x$active))
}
cmp <- function(x,y) stopifnot(isTRUE(all.equal(as.numeric(x),as.numeric(y),tolerance=1e-9)))
h3 <- read.csv(file.path(out,"05_H3_interactions.csv")); h4 <- read.csv(file.path(out,"05_H4_interactions.csv"))
for(i in which(h3$metric=="local_miss_pp")) {
 x <- h3[i,]
 if(x$window=="stress_90_103") {
   a <- subset(d,experiment=="factorial" & seed==x$seed & technology==x$technology & day>=90 & day<=103)
   get <- function(g,s) metric(subset(a,governance==g & scenario==s),"local_miss_pp")
 } else {
   a <- subset(fac,seed==x$seed & technology==x$technology)
   get <- function(g,s) {q<-subset(a,governance==g & scenario==s);100*q$local_miss_rate}
 }
 cmp((get("adaptive","compound_stress")-get("adaptive","baseline"))-(get("fixed","compound_stress")-get("fixed","baseline")),x$difference)
}
for(i in which(h4$metric=="active_error_pp")) {
 x <- h4[i,]
 if(x$window=="stress_90_103") {
   a <- subset(d,experiment=="factorial" & seed==x$seed & scenario==x$scenario & day>=90 & day<=103)
   get <- function(g,t) metric(subset(a,governance==g & technology==t),"active_error_pp")
 } else {
   a <- subset(fac,seed==x$seed & scenario==x$scenario)
   get <- function(g,t) {q<-subset(a,governance==g & technology==t);100*q$active_decision_error_rate}
 }
 cmp((get("adaptive","high")-get("fixed","high"))-(get("adaptive","low")-get("fixed","low")),x$difference)
}
w <- read.csv(file.path(out,"08_H7_common_window_pairs.csv"))
for(i in seq_len(nrow(w))) {
 x<-w[i,]; a<-subset(d,experiment=="core" & seed==x$seed & scenario==x$scenario)
 pol<-strsplit(x$contrast,"-",fixed=TRUE)[[1]]
 l<-subset(a,rollout==pol[1]); rr<-subset(a,rollout==pol[2])
 start<-max(min(l$day[l$active==500]),min(rr$day[rr$active==500]))
 l<-subset(l,day>=start);rr<-subset(rr,day>=start)
 stopifnot(nrow(l)==nrow(rr),all(l$active==500),all(rr$active==500))
 cmp(metric(l,x$metric)-metric(rr,x$metric),x$difference)
}
p <- read.csv(file.path(out,"08_H7_whole_pairs.csv"))
for(i in which(p$metric %in% c("failure_cost","total_cost","active_store_days","final_active","net_savings_vs_non_ai","network_error_pp","fulfilment_pp","active_error_pp"))) {
 x<-p[i,];pol<-strsplit(x$contrast,"-",fixed=TRUE)[[1]]
 a<-subset(core,seed==x$seed & scenario==x$scenario & rollout==pol[1]);b<-subset(core,seed==x$seed & scenario==x$scenario & rollout==pol[2])
 get<-function(q,m) switch(m,network_error_pp=100*q$network_decision_error_rate,fulfilment_pp=100*q$fulfillment_rate,active_error_pp=100*q$active_decision_error_rate,q[[m]])
 cmp(get(a,x$metric)-get(b,x$metric),x$difference)
}
cat("R cross-check passed: H3/H4 primary interactions and H7 supported whole/common-window metrics.\n")
capture.output(sessionInfo(),file=file.path(args[2],"R_sessionInfo.txt"))
