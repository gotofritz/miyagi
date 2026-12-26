# What the repository already had on GitHub, adopted into Terraform's state by
# the first apply. After that, these blocks do nothing and can go.

import {
  to = module.miyagi.github_repository.this
  id = "miyagi"
}

import {
  to = module.miyagi.github_branch_default.this
  id = "miyagi"
}
