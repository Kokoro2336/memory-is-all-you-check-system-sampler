; ModuleID = 'src/DoubleFree.cpp'
source_filename = "src/DoubleFree.cpp"
target datalayout = "e-m:e-p270:32:32-p271:32:32-p272:64:64-i64:64-i128:128-f80:128-n8:16:32:64-S128"
target triple = "x86_64-unknown-linux-gnu"

@.str = private unnamed_addr constant [3 x i8] c"%d\00", align 1
@testList = dso_local global [7 x ptr] [ptr @_Z5test0v, ptr @_Z5test1v, ptr @_Z5test2v, ptr @_Z5test3v, ptr @_Z5test4v, ptr @_Z5test5v, ptr @_Z5test6v], align 16
@.str.1 = private unnamed_addr constant [10 x i8] c"test %ld\0A\00", align 1

; Function Attrs: mustprogress noinline nounwind optnone uwtable
define dso_local void @_Z5test0v() #0 {
  %1 = alloca ptr, align 8
  %2 = call noalias ptr @malloc(i64 noundef 4) #6
  store ptr %2, ptr %1, align 8
  %3 = load ptr, ptr %1, align 8
  store i32 1, ptr %3, align 4
  %4 = load ptr, ptr %1, align 8
  call void @free(ptr noundef %4) #7
  ret void
}

; Function Attrs: nounwind allocsize(0)
declare noalias ptr @malloc(i64 noundef) #1

; Function Attrs: nounwind
declare void @free(ptr noundef) #2

; Function Attrs: mustprogress noinline nounwind optnone uwtable
define dso_local void @_Z5test1v() #0 {
  %1 = alloca ptr, align 8
  %2 = call noalias ptr @malloc(i64 noundef 4) #6
  store ptr %2, ptr %1, align 8
  %3 = load ptr, ptr %1, align 8
  store i32 1, ptr %3, align 4
  %4 = load ptr, ptr %1, align 8
  call void @free(ptr noundef %4) #7
  %5 = load ptr, ptr %1, align 8
  call void @free(ptr noundef %5) #7
  %6 = load ptr, ptr %1, align 8
  store i32 2, ptr %6, align 4
  ret void
}

; Function Attrs: mustprogress noinline optnone uwtable
define dso_local void @_Z5test2v() #3 {
  %1 = alloca ptr, align 8
  %2 = alloca i32, align 4
  %3 = call noalias ptr @malloc(i64 noundef 4) #6
  store ptr %3, ptr %1, align 8
  %4 = load ptr, ptr %1, align 8
  store i32 1, ptr %4, align 4
  %5 = load ptr, ptr %1, align 8
  call void @free(ptr noundef %5) #7
  %6 = call i32 (ptr, ...) @__isoc23_scanf(ptr noundef @.str, ptr noundef %2)
  %7 = load i32, ptr %2, align 4
  %8 = icmp sgt i32 %7, 0
  br i1 %8, label %9, label %11

9:                                                ; preds = %0
  %10 = load ptr, ptr %1, align 8
  call void @free(ptr noundef %10) #7
  br label %11

11:                                               ; preds = %9, %0
  %12 = load ptr, ptr %1, align 8
  store i32 2, ptr %12, align 4
  ret void
}

declare i32 @__isoc23_scanf(ptr noundef, ...) #4

; Function Attrs: mustprogress noinline nounwind optnone uwtable
define dso_local void @_Z5test3v() #0 {
  %1 = alloca ptr, align 8
  %2 = alloca ptr, align 8
  %3 = alloca i32, align 4
  %4 = call noalias ptr @malloc(i64 noundef 4) #6
  store ptr %4, ptr %1, align 8
  %5 = call noalias ptr @malloc(i64 noundef 4) #6
  store ptr %5, ptr %2, align 8
  %6 = load ptr, ptr %2, align 8
  store i32 2, ptr %6, align 4
  %7 = load ptr, ptr %1, align 8
  store i32 1, ptr %7, align 4
  %8 = load ptr, ptr %1, align 8
  call void @free(ptr noundef %8) #7
  store i32 0, ptr %3, align 4
  br label %9

9:                                                ; preds = %14, %0
  %10 = load i32, ptr %3, align 4
  %11 = icmp slt i32 %10, 10
  br i1 %11, label %12, label %17

12:                                               ; preds = %9
  %13 = load ptr, ptr %1, align 8
  call void @free(ptr noundef %13) #7
  br label %14

14:                                               ; preds = %12
  %15 = load i32, ptr %3, align 4
  %16 = add nsw i32 %15, 1
  store i32 %16, ptr %3, align 4
  br label %9, !llvm.loop !6

17:                                               ; preds = %9
  %18 = load ptr, ptr %2, align 8
  call void @free(ptr noundef %18) #7
  %19 = load ptr, ptr %1, align 8
  store i32 2, ptr %19, align 4
  %20 = load ptr, ptr %2, align 8
  store i32 4, ptr %20, align 4
  ret void
}

; Function Attrs: mustprogress noinline nounwind optnone uwtable
define dso_local void @_Z5_freePi(ptr noundef %0) #0 {
  %2 = alloca ptr, align 8
  store ptr %0, ptr %2, align 8
  %3 = load ptr, ptr %2, align 8
  call void @free(ptr noundef %3) #7
  ret void
}

; Function Attrs: mustprogress noinline nounwind optnone uwtable
define dso_local void @_Z5test4v() #0 {
  %1 = alloca ptr, align 8
  %2 = call noalias ptr @malloc(i64 noundef 4) #6
  store ptr %2, ptr %1, align 8
  %3 = load ptr, ptr %1, align 8
  store i32 1, ptr %3, align 4
  %4 = load ptr, ptr %1, align 8
  call void @free(ptr noundef %4) #7
  %5 = load ptr, ptr %1, align 8
  call void @_Z5_freePi(ptr noundef %5)
  %6 = load ptr, ptr %1, align 8
  store i32 4, ptr %6, align 4
  ret void
}

; Function Attrs: mustprogress noinline nounwind optnone uwtable
define dso_local void @_Z5test5v() #0 {
  %1 = alloca ptr, align 8
  %2 = alloca ptr, align 8
  %3 = alloca ptr, align 8
  %4 = alloca ptr, align 8
  %5 = call noalias ptr @malloc(i64 noundef 4) #6
  store ptr %5, ptr %1, align 8
  %6 = load ptr, ptr %1, align 8
  store i32 1, ptr %6, align 4
  %7 = load ptr, ptr %1, align 8
  store ptr %7, ptr %2, align 8
  %8 = load ptr, ptr %1, align 8
  call void @free(ptr noundef %8) #7
  %9 = call noalias ptr @malloc(i64 noundef 4) #6
  store ptr %9, ptr %3, align 8
  %10 = load ptr, ptr %3, align 8
  store i32 2, ptr %10, align 4
  %11 = call noalias ptr @malloc(i64 noundef 4) #6
  store ptr %11, ptr %4, align 8
  %12 = load ptr, ptr %4, align 8
  store i32 3, ptr %12, align 4
  %13 = load ptr, ptr %3, align 8
  store ptr %13, ptr %1, align 8
  %14 = load ptr, ptr %4, align 8
  store ptr %14, ptr %3, align 8
  %15 = load ptr, ptr %2, align 8
  store ptr %15, ptr %4, align 8
  %16 = load ptr, ptr %2, align 8
  call void @free(ptr noundef %16) #7
  ret void
}

; Function Attrs: mustprogress noinline nounwind optnone uwtable
define dso_local void @_Z5test6v() #0 {
  %1 = alloca ptr, align 8
  %2 = alloca ptr, align 8
  %3 = alloca ptr, align 8
  %4 = alloca ptr, align 8
  %5 = call noalias ptr @malloc(i64 noundef 4) #6
  store ptr %5, ptr %1, align 8
  %6 = load ptr, ptr %1, align 8
  store i32 1, ptr %6, align 4
  store ptr %1, ptr %2, align 8
  %7 = load ptr, ptr %1, align 8
  call void @free(ptr noundef %7) #7
  %8 = call noalias ptr @malloc(i64 noundef 4) #6
  store ptr %8, ptr %3, align 8
  %9 = load ptr, ptr %3, align 8
  store i32 2, ptr %9, align 4
  %10 = call noalias ptr @malloc(i64 noundef 4) #6
  store ptr %10, ptr %4, align 8
  %11 = load ptr, ptr %4, align 8
  store i32 3, ptr %11, align 4
  %12 = load ptr, ptr %3, align 8
  store ptr %12, ptr %1, align 8
  %13 = load ptr, ptr %4, align 8
  store ptr %13, ptr %3, align 8
  %14 = load ptr, ptr %2, align 8
  %15 = load ptr, ptr %14, align 8
  store ptr %15, ptr %4, align 8
  %16 = load ptr, ptr %2, align 8
  %17 = load ptr, ptr %16, align 8
  call void @free(ptr noundef %17) #7
  %18 = load ptr, ptr %4, align 8
  call void @free(ptr noundef %18) #7
  %19 = load ptr, ptr %3, align 8
  call void @free(ptr noundef %19) #7
  ret void
}

; Function Attrs: mustprogress noinline norecurse optnone uwtable
define dso_local noundef i32 @main() #5 {
  %1 = alloca i32, align 4
  %2 = alloca i64, align 8
  store i32 0, ptr %1, align 4
  store i64 0, ptr %2, align 8
  br label %3

3:                                                ; preds = %12, %0
  %4 = load i64, ptr %2, align 8
  %5 = icmp ult i64 %4, 7
  br i1 %5, label %6, label %15

6:                                                ; preds = %3
  %7 = load i64, ptr %2, align 8
  %8 = call i32 (ptr, ...) @printf(ptr noundef @.str.1, i64 noundef %7)
  %9 = load i64, ptr %2, align 8
  %10 = getelementptr inbounds nuw [7 x ptr], ptr @testList, i64 0, i64 %9
  %11 = load ptr, ptr %10, align 8
  call void %11()
  br label %12

12:                                               ; preds = %6
  %13 = load i64, ptr %2, align 8
  %14 = add i64 %13, 1
  store i64 %14, ptr %2, align 8
  br label %3, !llvm.loop !8

15:                                               ; preds = %3
  ret i32 0
}

declare i32 @printf(ptr noundef, ...) #4

attributes #0 = { mustprogress noinline nounwind optnone uwtable "frame-pointer"="all" "min-legal-vector-width"="0" "no-trapping-math"="true" "stack-protector-buffer-size"="8" "target-cpu"="x86-64" "target-features"="+cmov,+cx8,+fxsr,+mmx,+sse,+sse2,+x87" "tune-cpu"="generic" }
attributes #1 = { nounwind allocsize(0) "frame-pointer"="all" "no-trapping-math"="true" "stack-protector-buffer-size"="8" "target-cpu"="x86-64" "target-features"="+cmov,+cx8,+fxsr,+mmx,+sse,+sse2,+x87" "tune-cpu"="generic" }
attributes #2 = { nounwind "frame-pointer"="all" "no-trapping-math"="true" "stack-protector-buffer-size"="8" "target-cpu"="x86-64" "target-features"="+cmov,+cx8,+fxsr,+mmx,+sse,+sse2,+x87" "tune-cpu"="generic" }
attributes #3 = { mustprogress noinline optnone uwtable "frame-pointer"="all" "min-legal-vector-width"="0" "no-trapping-math"="true" "stack-protector-buffer-size"="8" "target-cpu"="x86-64" "target-features"="+cmov,+cx8,+fxsr,+mmx,+sse,+sse2,+x87" "tune-cpu"="generic" }
attributes #4 = { "frame-pointer"="all" "no-trapping-math"="true" "stack-protector-buffer-size"="8" "target-cpu"="x86-64" "target-features"="+cmov,+cx8,+fxsr,+mmx,+sse,+sse2,+x87" "tune-cpu"="generic" }
attributes #5 = { mustprogress noinline norecurse optnone uwtable "frame-pointer"="all" "min-legal-vector-width"="0" "no-trapping-math"="true" "stack-protector-buffer-size"="8" "target-cpu"="x86-64" "target-features"="+cmov,+cx8,+fxsr,+mmx,+sse,+sse2,+x87" "tune-cpu"="generic" }
attributes #6 = { nounwind allocsize(0) }
attributes #7 = { nounwind }

!llvm.module.flags = !{!0, !1, !2, !3, !4}
!llvm.ident = !{!5}

!0 = !{i32 1, !"wchar_size", i32 4}
!1 = !{i32 8, !"PIC Level", i32 2}
!2 = !{i32 7, !"PIE Level", i32 2}
!3 = !{i32 7, !"uwtable", i32 2}
!4 = !{i32 7, !"frame-pointer", i32 2}
!5 = !{!"clang version 21.0.0git (https://github.com/llvm/llvm-project.git 8122bb9dbe39a1dde77eb4aad76bf1c0e70b2d89)"}
!6 = distinct !{!6, !7}
!7 = !{!"llvm.loop.mustprogress"}
!8 = distinct !{!8, !7}
