# frozen_string_literal: true
require "json"
machines = JSON.parse(File.read(File.join(__dir__, "machines.json")))
Vagrant.configure("2") do |config|
  config.vm.box = ENV.fetch("LAB_BOX", "bento/ubuntu-24.04")
  config.vm.synced_folder ".", "/vagrant", disabled: true
  config.vm.boot_timeout = 600
  machines.each do |name, spec|
    config.vm.define name, autostart: name != "extra" do |vm|
      vm.vm.hostname = name
      spec["ips"].each do |ip|
        net = ip.split(".")[2]
        vm.vm.network "private_network", ip: ip, virtualbox__intnet: "cloudops-zbx-#{net}"
      end
      if name == "portal" || name == "web"
        vm.vm.network "forwarded_port", guest: name == "portal" ? 443 : 80,
          host: name == "portal" ? 8443 : 8088, host_ip: "127.0.0.1", auto_correct: false
      end
      vm.vm.provider "virtualbox" do |v|
        v.memory = spec["ram"]
        v.cpus = name == "portal" ? 2 : 1
        v.gui = false
      end
    end
  end
end
