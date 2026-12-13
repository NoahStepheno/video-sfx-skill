// Build two entry points to the same portable Python runtime.
package main

import (
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"syscall"
	"unsafe"
)

var gui string

func main() {
	executable, err := os.Executable()
	if err != nil {
		panic(err)
	}
	home := filepath.Dir(executable)
	python := "python.exe"
	if gui == "yes" {
		python = "pythonw.exe"
	}
	args := append([]string{filepath.Join(home, "app", "scripts", "sfx.py")}, os.Args[1:]...)
	command := exec.Command(filepath.Join(home, "runtime", python), args...)
	if gui != "yes" {
		command.Stdin, command.Stdout, command.Stderr = os.Stdin, os.Stdout, os.Stderr
	}
	if err := command.Run(); err != nil {
		if gui == "yes" {
			message, _ := syscall.UTF16PtrFromString("启动失败，请完整解压 Windows x64 制作台，运行 VideoSFX-CLI.exe doctor 检查安装。")
			title, _ := syscall.UTF16PtrFromString("Video SFX")
			syscall.NewLazyDLL("user32.dll").NewProc("MessageBoxW").Call(0, uintptr(unsafe.Pointer(message)), uintptr(unsafe.Pointer(title)), 0x10)
		} else if _, ok := err.(*exec.ExitError); !ok {
			fmt.Fprintln(os.Stderr, err)
		}
		os.Exit(1)
	}
}
