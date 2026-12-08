# Homebrew formula template. It lives in the tap repository (github.com/damschwartz/homebrew-tap, file
# Formula/kicad-rulebook.rb). After each release: update url and sha256 (`shasum -a 256 <tarball>`), and the
# resource blocks if dependencies changed (`brew update-python-resources Formula/kicad-rulebook.rb`).
class KicadRulebook < Formula
  include Language::Python::Virtualenv

  desc "KiCad design rules with automatic checks, BOM/pricing, JLC output and assembly guides"
  homepage "https://github.com/damschwartz/kicad-rulebook"
  url "https://github.com/damschwartz/kicad-rulebook/archive/refs/tags/v0.1.0.tar.gz"
  sha256 "REPLACE_WITH_SHA256_OF_THE_RELEASE_TARBALL"
  license "MIT"

  depends_on "pymupdf"          # assembly guide (PDF); Homebrew ships it as a formula
  depends_on "python@3.13"

  def install
    virtualenv_install_with_resources
  end

  def caveats
    <<~EOS
      kicad-rulebook needs kicad-cli from KiCad 8 or newer:
        brew install --cask kicad
      Check the setup with:
        krb doctor
    EOS
  end

  test do
    assert_match "kicad-rulebook", shell_output("#{bin}/krb --version")
    assert_match "SCH-019", shell_output("#{bin}/krb rules list")
  end
end
