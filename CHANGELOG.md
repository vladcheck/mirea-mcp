# Changelog

## [0.5.0](https://github.com/vladcheck/mirea-mcp/compare/v0.4.0...v0.5.0) (2026-12-17)


### Features

* list all downloadable course files in one call ([c81eafa](https://github.com/vladcheck/mirea-mcp/commit/c81eafaf5292baed8f7bd614f77b36e17a9036dc))

## [0.4.0](https://github.com/vladcheck/mirea-mcp/compare/v0.3.0...v0.4.0) (2026-12-12)


### Features

* list MCP tools in --help output ([882748d](https://github.com/vladcheck/mirea-mcp/commit/882748deb7989cc815f1b7775d0b498c6d02318c))

## [0.3.0](https://github.com/vladcheck/mirea-mcp/compare/v0.2.2...v0.3.0) (2026-12-10)


### Features

* add downloads_dir setting with env override and provenance ([775524a](https://github.com/vladcheck/mirea-mcp/commit/775524af025112f16b745c087b1dc447ec095faa))
* add mirea_download tool for SDO file downloads ([50ada3d](https://github.com/vladcheck/mirea-mcp/commit/50ada3dfad81884eff68edd4ab1419c04747e5b9))
* add SdoClient.download_file for SDO file downloads ([f6a27d7](https://github.com/vladcheck/mirea-mcp/commit/f6a27d70c9ec49c14fbc85ef906030bfcf7f19f9))
* course sections listing tool (mirea_materials) ([1b611f9](https://github.com/vladcheck/mirea-mcp/commit/1b611f9873313f1d3911b9c59f5adc22f0f6e172))
* expose assignment attachments in work payloads ([4be9afc](https://github.com/vladcheck/mirea-mcp/commit/4be9afc1994235e2ea146d70048188ea08d00b30)), closes [#35](https://github.com/vladcheck/mirea-mcp/issues/35)
* resolve materials folders by id ([92af9ba](https://github.com/vladcheck/mirea-mcp/commit/92af9ba0d32dd6001b9807790c50ffebaf772ddc)), closes [#34](https://github.com/vladcheck/mirea-mcp/issues/34)
* work items of mirea_materials carry attachments ([179d79b](https://github.com/vladcheck/mirea-mcp/commit/179d79bf26e5dad61b15d92ee043961a49fa1010))


### Bug Fixes

* dead-session auth errors of materials listing carry hint ([77eb083](https://github.com/vladcheck/mirea-mcp/commit/77eb083d8b4c645f4c55258e5569108a52b26064))
* dead-session raise in _get_page carries SSO hint ([beb7a71](https://github.com/vladcheck/mirea-mcp/commit/beb7a71111a8f8470e20e54db005d12cd9f6b0e7))
* read streaming response before parsing module target ([3109096](https://github.com/vladcheck/mirea-mcp/commit/3109096b00314073a84d596a03fa3055508bedef))
* stream every redirect hop in download and module resolve ([90c5b91](https://github.com/vladcheck/mirea-mcp/commit/90c5b914be8af14d21bccb0ff093c7bc4987a2ec))
* treat е and э as equivalent in fuzzy matching ([54a073c](https://github.com/vladcheck/mirea-mcp/commit/54a073ce4110653f818e471c1e641e5e8b004655))
* validate and percent-encode download file URLs ([0d0ed30](https://github.com/vladcheck/mirea-mcp/commit/0d0ed3090212038cc2f778214aa3b57951ea2597))


### Performance Improvements

* parallelize disciplines grade scraping ([61a2d26](https://github.com/vladcheck/mirea-mcp/commit/61a2d26ee9707257ecea045bcdc544b4a82dac1b))

## [0.2.2](https://github.com/vladcheck/mirea-mcp/compare/v0.2.1...v0.2.2) (2026-12-07)


### Bug Fixes

* **ci:** docs-only PRs must still satisfy required checks ([4016b5d](https://github.com/vladcheck/mirea-mcp/commit/4016b5d115f86d8a4830301256a890dd12fcd554))

## [0.2.1](https://github.com/vladcheck/mirea-mcp/compare/v0.2.0...v0.2.1) (2026-12-03)


### Bug Fixes

* **ci:** build distributions before PyPI publish in release workflow ([ba910de](https://github.com/vladcheck/mirea-mcp/commit/ba910de69e49de3dd142a59e444b5c3d389dcab5))
* **settings:** constant keychain account with legacy-entry migration ([4314960](https://github.com/vladcheck/mirea-mcp/commit/4314960a5007c7e3eba14c2e1e5f1d7c4311f004))

## [0.2.0](https://github.com/vladcheck/mirea-mcp/compare/v0.1.1...v0.2.0) (2026-12-03)


### Features

* **cli:** typer shell — serve, setup, config with hidden password input ([bbc07d0](https://github.com/vladcheck/mirea-mcp/commit/bbc07d0eee76fe31c7ffc5ac3890cee74872f0e0))
* **config:** provenance-tracking credential resolver with install-safe paths ([d39a4dd](https://github.com/vladcheck/mirea-mcp/commit/d39a4dd030518f5103f97fd518bb11ab30c9d5a2))


### Bug Fixes

* **cli:** config set --password must not prompt for email ([18e4e0c](https://github.com/vladcheck/mirea-mcp/commit/18e4e0c7fad50a2745466e0c8a1a6beceb5f677b))

## [0.1.1](https://github.com/vladcheck/mirea-mcp/compare/v0.1.0...v0.1.1) (2026-12-03)


### Bug Fixes

* stale paths and configuration ([91b73ef](https://github.com/vladcheck/mirea-mcp/commit/91b73efce4f6ccd9a58e32adb83fc2b7ca79dbd2))
* не сеять мёртвую сессию СДО в jar перед OIDC-проездом ([f48bf70](https://github.com/vladcheck/mirea-mcp/commit/f48bf701fe552875369649b14977681254e91529))
