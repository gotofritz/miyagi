# This repository's settings. ./modules/repository has the rules every repository
# shares, and the default of each argument left out here.

module "miyagi" {
  source = "./modules/repository"

  name        = "miyagi"
  description = "A personal organiser of programming katas"

  has_projects = true

  # The checks a pull request waits for, by job name. Rename a job here too, or
  # a pull request waits for a check that never reports.
  required_checks = [
    "make qa",
    "Conventional Commit title",
  ]
}
