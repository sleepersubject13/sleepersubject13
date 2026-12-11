# Hello! Komdu sæll og blessaður! :-)

👨🏼‍💻 I'm **Jim Kelly**, a software engineer who fell in love with the craft years ago. I love building things, understanding how technology works, and learning new languages, both human and programming languages.

My work spans mobile and web development, primarily using **Flutter, Dart, TypeScript, and Next.js**, as well as backend development with **NestJS**. I also have a particular interest in **Modern C++**, especially concurrency, multithreading, and systems programming.

I'm an open-source contributor to [**Mozilla Firefox**](https://www.firefox.com/en-US/) and [**web3dart**](https://pub.dev/packages/web3dart), with three landed contributions to Firefox's codebase across C++ and Python.

I enjoy moving between high-level application development and lower-level engineering problems. There's always something interesting to learn. Wouldn't you agree? ^_^

---

## 🛠️ Technologies & Tools

### ⚙️ Modern C++, C, Nim, Python & Systems Programming

[![C++](https://skillicons.dev/icons?i=cpp)](https://isocpp.org)
[![C](https://skillicons.dev/icons?i=c)](https://www.c-language.org/)
[![Nim](https://skillicons.dev/icons?i=nim)](https://nim-lang.org/)
[![Python](https://skillicons.dev/icons?i=python)](https://www.python.org/)
[![CMake](https://skillicons.dev/icons?i=cmake)](https://cmake.org)

**Areas of interest:** Modern C++, concurrency, multithreading, mutexes, shared state management, and synchronization. I also use Python for scripting and automation.

Currently exploring **OpenCV** and **SFML**, with an interest in computer vision, multimedia, and graphics programming.

[![OpenCV](https://skillicons.dev/icons?i=opencv)](https://opencv.org/)
[![SFML](https://img.shields.io/badge/SFML-8CC445?style=for-the-badge&labelColor=20232A)](https://www.sfml-dev.org/)

### 📱 Mobile Development

[![Flutter](https://skillicons.dev/icons?i=flutter)](https://flutter.dev)
[![Dart](https://skillicons.dev/icons?i=dart)](https://dart.dev)

### 🌐 Web Development

[![TypeScript](https://skillicons.dev/icons?i=ts)](https://www.typescriptlang.org)
[![JavaScript](https://skillicons.dev/icons?i=js)](https://developer.mozilla.org/en-US/docs/Web/JavaScript)
[![React](https://skillicons.dev/icons?i=react)](https://react.dev)
[![Next.js](https://skillicons.dev/icons?i=nextjs)](https://nextjs.org)

### 🔗 Web3 Development

[![Solidity](https://skillicons.dev/icons?i=solidity)](https://www.soliditylang.org/)

### ☁️ Backend & Infrastructure

[![NestJS](https://skillicons.dev/icons?i=nestjs)](https://nestjs.com/)
[![PostgreSQL](https://skillicons.dev/icons?i=postgres)](https://www.postgresql.org/)
[![Docker](https://skillicons.dev/icons?i=docker)](https://www.docker.com/)
[![Supabase](https://skillicons.dev/icons?i=supabase)](https://supabase.com)
[![Firebase](https://skillicons.dev/icons?i=firebase)](https://firebase.google.com)
[![AWS](https://skillicons.dev/icons?i=aws)](https://aws.amazon.com/)

**Experience:** Developing backend services with NestJS, working with PostgreSQL and Supabase, designing and integrating REST and GraphQL APIs, implementing payment workflows, and maintaining containerized development environments with Docker.

### 🔧 Tools

[![Git](https://skillicons.dev/icons?i=git)](https://git-scm.com)
[![GitHub](https://skillicons.dev/icons?i=github)](https://github.com)
[![Postman](https://skillicons.dev/icons?i=postman)](https://www.postman.com/)

---

![Technology Statistics](assets/tech-stack.svg)

---

## 🚀 Selected Projects

### [Auditory Gene Therapy](https://github.com/sleepersubject13/cochlea-sim)

Real-time multithreaded C++20 and SFML 3.0 simulation of AAV-OTOF gene therapy, otoferlin synthesis, and synaptic hearing restoration. Inspired by the inner-ear gene therapy breakthrough at Karolinska Institutet.

**Built with:** Modern C++20, SFML 3.0, CMake.

### [Travel Protocol](https://ethglobal.com/showcase/travel-protocol-1skiq)

A project developed with the MobiFi team for ETHGlobal Brussels 2024, exploring privacy-preserving hotel bookings using zero-knowledge proofs.

**Recognition:**

- 🏆 Second Place, Best ZK dApp, Polygon
- 🏆 Most Creative Use Case, Worldcoin

[Explore the project](https://ethglobal.com/showcase/travel-protocol-1skiq)

---

## 🌍 Open Source Contributions

### [Mozilla Firefox](https://github.com/mozilla-firefox/firefox)

[![Firefox](https://img.shields.io/badge/Firefox-Contributor-FF7139?style=for-the-badge&logo=firefoxbrowser&logoColor=white)](https://github.com/mozilla-firefox/firefox)
![C++](https://img.shields.io/badge/C++-00599C?style=for-the-badge&logo=cplusplus&logoColor=white)
![Python](https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white)
![Contributions](https://img.shields.io/badge/Landed_Contributions-3-2EA44F?style=for-the-badge)
![Firefox 164](https://img.shields.io/badge/Target_Release-Firefox_164-FF7139?style=for-the-badge)

Contributing to Firefox's codebase across C++ and Python, with work spanning DOM command handling, XPCOM interfaces, shutdown infrastructure, process environment management, and regression testing.

#### Bug 2101436: Restore os.environ in place in the webcompat test runner

![Status](https://img.shields.io/badge/Status-Landed-2EA44F?style=flat-square)
![Language](https://img.shields.io/badge/Language-Python-3776AB?style=flat-square&logo=python&logoColor=white)

Fixed an environment restoration issue in Firefox's web compatibility testing infrastructure, where assigning a dictionary directly to `os.environ` replaced Python's environment mapping without restoring the underlying process environment.

Implemented in-place restoration using `os.environ.clear()` and `os.environ.update()`, preserving the original environment mapping and preventing temporary environment variables from leaking into subsequently launched child processes.

**Validation:**

- Reproduced the original Ruff B003 static analysis error.
- Passed Ruff validation with zero errors and warnings after implementing the fix.
- Verified restoration of the original environment values and mapping identity through an independent Python runtime experiment.
- Confirmed that child processes no longer inherited temporary environment variables in the experiment.
- Passed Git whitespace validation.
- Reviewed and landed by Sylvestre Ledru.

**Landed:** December 11, 2026.

**Target release:** Firefox 164

**Contribution links:**

- [Bugzilla #2101436](https://bugzilla.mozilla.org/show_bug.cgi?id=2101436)
- [Phabricator Revision D351497](https://phabricator.services.mozilla.com/D351497)
- [Landed Git Commit](https://github.com/mozilla-firefox/firefox/commit/39cf5d2a57fb)

#### Bug 2068471: Consolidate nsTerminator test hooks into nsITerminatorTest

![Status](https://img.shields.io/badge/Status-Landed-2EA44F?style=flat-square)
![Component](https://img.shields.io/badge/Component-Core%20%3A%3A%20XPCOM-555555?style=flat-square)

Refactored Firefox's shutdown terminator testing infrastructure by consolidating test hooks into the dedicated `nsITerminatorTest` interface, removing obsolete observer-based testing mechanisms and an unused preference.

Reused the existing shutdown phase name mapping in `AppShutdown`, eliminating duplicated logic while preserving production crash reporting behaviour.

The contribution involved changes across C++, XPIDL, JavaScript, and generated TypeScript declarations, alongside multiple rounds of code review with Mozilla engineers.

**Validation:**

- Successfully compiled Firefox from source on Windows with zero compiler warnings.
- Passed both affected xpcshell regression tests, with 68 expected results and zero unexpected results.
- Passed C++ formatting, JavaScript linting, and whitespace checks.
- Approved by Jens Stutte and the crash reporting reviewers.

**Landed:** December 8, 2026, in Firefox's autoland repository.

**Target release:** Firefox 164

**Contribution links:**

- [Bugzilla #2068471](https://bugzilla.mozilla.org/show_bug.cgi?id=2068471)
- [Phabricator Revision D349806](https://phabricator.services.mozilla.com/D349806)
- [Landed Git Commit](https://github.com/mozilla-firefox/firefox/commit/5c78a7db4d52)
- [Lando](https://lando.moz.tools/D349806/)

#### Bug 2051535: Remove dead `rv` assignments in `nsCommandManager.cpp`

![Status](https://img.shields.io/badge/Status-Landed-2EA44F?style=flat-square)
![Language](https://img.shields.io/badge/Language-C++-00599C?style=flat-square&logo=cplusplus&logoColor=white)

Resolved a static analysis issue in Firefox's DOM command handling component by removing redundant assignments in `GetCommandState()` and `DoCommand()` while preserving existing behaviour.

Built Firefox Nightly from source on Windows, validated the patch through formatting checks and incremental compilation, and submitted it through Mozilla's Phabricator code review workflow.

**Target release:** Firefox 164

**Contribution links:**

- [Bugzilla #2051535](https://bugzilla.mozilla.org/show_bug.cgi?id=2051535)
- [Phabricator Revision D349483](https://phabricator.services.mozilla.com/D349483)
- [Landed Git Commit](https://github.com/mozilla-firefox/firefox/commit/a5c47d0f4806)

### [web3dart](https://github.com/xclud/web3dart)

[![Dart](https://img.shields.io/badge/Dart-0175C2?style=for-the-badge&logo=dart&logoColor=white)](https://dart.dev)
![Status](https://img.shields.io/badge/Status-Merged-2EA44F?style=for-the-badge)

**PR #170: Clarify EthereumAddress import from wallet package.**

Improved the documentation of web3dart, a Dart library for interacting with Ethereum, by clarifying the correct `EthereumAddress` import and updating the transaction example to help developers avoid import-related issues.

[View merged pull request](https://github.com/xclud/web3dart/pull/170)

---

## 🏆 Recognition

**ETHGlobal Brussels 2024**

Two prize-winning categories with the MobiFi team:

- 🏆 Second Place, Best ZK dApp, Polygon
- 🏆 Most Creative Use Case, Worldcoin

[View certificate](assets/ethglobal-brussels-2024-certificate.pdf)

---

## 🌱 Currently Exploring

- Modern C++ and advanced concurrency
- Multithreaded architectures and synchronization
- SFML and multimedia programming
- Systems programming
- Open-source software development
- The intersection of software, mathematics, and computer science
- New languages and cultures

---

## 🤝 Let's Connect

[![LinkedIn](https://img.shields.io/badge/LinkedIn-0A66C2?style=for-the-badge&logo=linkedin&logoColor=white)](https://linkedin.com/in/jimkelly-nzioka-3890b33b2)

[![Portfolio](https://img.shields.io/badge/Portfolio-20232A?style=for-the-badge&logo=googlechrome&logoColor=white)](https://sleepersubject13.github.io)

[![GitHub](https://skillicons.dev/icons?i=github)](https://github.com/sleepersubject13)
