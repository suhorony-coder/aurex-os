# Manual installation test (not yet performed)
Do this in a virtual machine (VirtualBox or similar) before installing on the laptop.
Use a new, empty virtual disk of 30 GB, and **disconnect the VM's network** to prove offline install.

Run once with BIOS, once with UEFI (VirtualBox: Settings, System, Enable EFI):
1. Boot the ISO. Open "Install AUREX OS".
2. Confirm no partitioning option is preselected.
3. Choose Erase disk. Confirm the summary and the final "Install now" warning appear.
4. Finish, remove the ISO, reboot.
5. Check: it boots; your new user can log in; the desktop matches the live one;
   `sudo ufw status` is active; Control Center settings survive a reboot.

Also try once with Secure Boot on (UEFI). Then test suspend, Wi-Fi, sound and brightness
on the HP ProBook from the live USB before installing there.
