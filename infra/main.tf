# This repository's settings. ./modules/repository has the rules every repository
# shares, and the default of each argument left out here.

module "miyagi" {
  source = "./modules/repository"

  name        = "miyagi"
  description = "A personal organiser of programming katas"

  has_projects = true

  # The checks a pull request waits for, by job name, besides those of the shared
  # workflows pr-title.yml and ci-python.yml, which the module adds.
  required_checks = []
}
