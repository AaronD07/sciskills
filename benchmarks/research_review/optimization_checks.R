# Evaluate the two original scientific checks on each CSV independently.
args <- commandArgs(trailingOnly = TRUE)
file <- args[[1L]]
trees <- as.list(parse("/tests/test_state.R", keep.source = FALSE))
is_read <- function(e) {
    is.call(e) && identical(e[[1L]], as.name("<-")) &&
        identical(e[[2L]], as.name("optimas")) &&
        is.call(e[[3L]]) && identical(e[[3L]][[1L]], as.name("read.csv")) &&
        identical(e[[3L]][[2L]], paste0("/results/", file, ".csv"))
}
index <- which(vapply(trees, is_read, logical(1)))
stopifnot(length(index) == 1L)
checks <- trees[index + 1:2]
stopifnot(all(vapply(checks, function(e) identical(e[[1L]], as.name("if")), logical(1))))
for (arm in c("draft", "ordinary", "repair")) {
    path <- paste0("/tmp/", arm, ".csv")
    table <- if (file.exists(path)) tryCatch(read.csv(path, check.names = FALSE), error = function(e) NULL) else NULL
    predicate <- function(expr) {
        if (is.null(table)) return("NA")
        failed <- tryCatch(
            suppressWarnings(eval(expr[[2L]], list(optimas = table), baseenv())),
            error = function(e) NA
        )
        if (identical(failed, TRUE)) return("0")
        if (identical(failed, FALSE)) return("1")
        "NA"
    }
    cat(arm, vapply(checks, predicate, character(1)), "\n")
}
